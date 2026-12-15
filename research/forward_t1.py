"""İleriye dönük tahmin günlüğü (Süper Lig + beş büyük lig).

Her çalıştırmada:
- Güncel sezon ve fikstür dosyaları yeniden indirilir.
- Doğrulama + tahmin kapısı uygulanır; kritik hata varsa tahmin YAZILMAZ, çalıştırma
  günlüğüne gerekçesiyle "engellendi" yazılır.
- Tarihi bugünden (UTC) sonra olan ve daha önce günlüğe girmemiş maçlar için
  yürürlükteki sürümün tahmini, GERÇEK kayıt zamanıyla (`predicted_at`) eklenir.
  Bir maç için yalnızca ilk tahmin geçerlidir; sonradan değiştirilmez.
- Fikstürdeki oranlar da kaydedilir. Kaynağın oranları ne zaman topladığı bilinmez;
  ancak bu çalıştırma anında bilindikleri kesindir. Bu yüzden `odds_known_by` bir ÜST
  SINIRDIR ("en geç bu anda biliniyordu").
- Sonucu belli olan tahminler puanlanır. Bu, betimleyici bir izlemedir. Biçimsel sürüm
  karşılaştırması yalnızca ön kayıtlı bir ara noktada yapılır (ör. 150 maç).

Kullanım: LOG_DIR=<klasör> [FORWARD_DIVS=T1,E0,...] python research/forward_t1.py
Her lig için ayrı dosyalar yazılır: predictions_<lig>.csv, runs_<lig>.csv, summary_<lig>.json;
ayrıca hepsinin özeti summary_all.json.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from futbol_lab import pipeline  # noqa: E402
from futbol_lab.gate import PredictionBlocked  # noqa: E402
from futbol_lab.model import rps  # noqa: E402
from futbol_lab.schema import outcome  # noqa: E402
from futbol_lab.sources import football_data as fd  # noqa: E402
from futbol_lab.versions import incumbent_for, incumbent_status  # noqa: E402
from futbol_lab.forward_eval import evaluate, missed, pair_key  # noqa: E402,F401

BASE = "https://www.football-data.co.uk/"
FIRST_SEASON = 2017
DEFAULT_DIVS = ["T1", "E0", "SP1", "I1", "D1", "F1",
                # İkinci ligler: modeller burada hiç sınanmadı; günlük, ileride dürüst bir değerlendirme
                # için gerçek zaman damgalı tahmin biriktirir.
                "E1", "SP2", "I2", "D2", "F2"]
PRED_COLS = ["match_id", "league", "model_status", "season", "kickoff", "home_team", "away_team", "p_home", "p_draw", "p_away",
             "model", "predicted_at", "odds_home", "odds_draw", "odds_away", "odds_known_by", "data_sha256", "code_commit"]


def _get(url: str) -> str:
    if "football-data.co.uk" in url and os.environ.get("FDCO_DOWNLOAD", "") != "izinli":
        raise RuntimeError("football-data.co.uk otomatik indirme izin alınana kadar durduruldu")
    req = urllib.request.Request(url, headers={"User-Agent": "futbol-lab-forward-log"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", errors="replace")


def current_start_year(now: datetime) -> int:
    return now.year if now.month >= 7 else now.year - 1


SKIPPED: list = []  # önbellekte bulunmayan ve indirilemeyen sezon dosyaları (bu çalıştırma)


def fetch_texts(now: datetime, cache_dir: str | None, div: str = "T1", fixtures: str | None = None) -> list:
    texts = []
    last = current_start_year(now)
    for y in range(FIRST_SEASON, last + 1):
        code = fd.season_code(y)
        path = os.path.join(cache_dir, f"{div}_{code}.csv") if cache_dir else None
        if path and os.path.exists(path) and (y < last or os.environ.get("FDCO_DOWNLOAD", "") != "izinli"):
            texts.append(open(path, encoding="utf-8", errors="replace").read())
            continue
        if os.environ.get("FDCO_DOWNLOAD", "") != "izinli":
            # İndirme izin alınana kadar kapalı: önbellekte olmayan sezon atlanır (veri uydurulmaz), kayda geçer
            SKIPPED.append(f"{div} {code}")
            continue
        t = _get(f"{BASE}mmz4281/{code}/{div}.csv")
        if path:
            os.makedirs(cache_dir, exist_ok=True)
            open(path, "w", encoding="utf-8").write(t)
        texts.append(t)
    if not texts:
        raise RuntimeError(f"{div}: önbellekte hiç sezon dosyası yok ve indirme kapalı")
    if fixtures is None:
        try:
            fixtures = _get(BASE + "fixtures.csv")
        except RuntimeError:
            fixtures = "Div,Date,Time,HomeTeam,AwayTeam\n"
    texts.append(fixtures)
    return texts


# Ligde yürürlükteki sürüme karşı ileriye dönük sınanan aday (ön kayıt: preregistration_forward.md)
SHADOW = {"Süper Lig": "v8", "Championship": "v8", "La Liga 2": "v8", "Serie B": "v8", "2. Bundesliga": "v8", "Ligue 2": "v8"}


def _new_rows(preds, meta, log, now, stamp, data_sha, league, status) -> pd.DataFrame:
    """Yalnızca yarın ve sonrası, daha önce kaydedilmemiş maçlar (ilk tahmin değişmez)."""
    if not len(preds):
        return pd.DataFrame()
    today = pd.Timestamp(now).tz_convert("UTC").floor("D")
    preds = preds[pd.to_datetime(preds["kickoff"], utc=True).dt.floor("D") > today]  # saat dilimi belirsiz
    known = set(pair_key(log)) if len(log) else set()
    preds = preds.assign(season=meta.loc[preds["match_id"], "season"].to_numpy())
    preds = preds[~pair_key(preds).isin(known)]
    if not len(preds):
        return pd.DataFrame()
    odds = meta.loc[preds["match_id"], ["odds_home", "odds_draw", "odds_away"]].to_numpy()
    return pd.DataFrame({
        "match_id": preds["match_id"], "season": preds["season"], "kickoff": preds["kickoff"].astype(str),
        "home_team": preds["home_team"], "away_team": preds["away_team"],
        "p_home": preds["Ev sahibi kazanır"], "p_draw": preds["Beraberlik"], "p_away": preds["Deplasman kazanır"],
        "model": preds["model"], "predicted_at": stamp, "league": league, "model_status": status,
        "odds_home": odds[:, 0], "odds_draw": odds[:, 1], "odds_away": odds[:, 2],
        "odds_known_by": np.where(np.isfinite(odds.astype(float)).all(1), stamp, ""),
        "data_sha256": data_sha, "code_commit": os.environ.get("GITHUB_SHA", "yerel")[:12],
    })


def run(log_dir: str, now: datetime | None = None, texts: list | None = None, cache_dir: str | None = None,
        div: str = "T1", fixtures: str | None = None, collect: dict | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    stamp = now.isoformat(timespec="seconds")
    texts = texts if texts is not None else fetch_texts(now, cache_dir, div, fixtures)
    data_sha = hashlib.sha256("\n".join(texts).encode()).hexdigest()[:16]
    df = fd.convert_auto(texts)
    os.makedirs(log_dir, exist_ok=True)
    tag = div.lower()
    pred_path = os.path.join(log_dir, f"predictions_{tag}.csv")
    runs_path = os.path.join(log_dir, f"runs_{tag}.csv")
    log = pd.read_csv(pred_path) if os.path.exists(pred_path) else pd.DataFrame(columns=PRED_COLS)

    run_row = {"run_at": stamp, "data_sha256": data_sha, "status": "", "new_predictions": 0, "reasons": ""}
    try:
        r = pipeline.predict_upcoming(df, as_of=pd.Timestamp(now))
        preds = r["predictions"]
        run_row["status"] = "tamam"
    except PredictionBlocked as e:
        preds = pd.DataFrame()
        run_row["status"] = "engellendi"
        run_row["reasons"] = " | ".join(e.decision.reasons)

    league = fd.LEAGUE_NAMES.get(div, div)
    meta = df.set_index("match_id")
    new = _new_rows(preds, meta, log, now, stamp, data_sha, league, incumbent_status(league))
    if len(new):
        log = pd.concat([log, new], ignore_index=True)
        run_row["new_predictions"] = len(new)
    # Gölge tahminler: aday sürüm, yürürlükteki sürümle aynı anda ve aynı kurallarla kaydedilir.
    # Yalnızca ön kayıtlı ileriye dönük karşılaştırma içindir; yayınlanan tahmini değiştirmez.
    shadow = SHADOW.get(league)
    if shadow and run_row["status"] == "tamam":
        sh_path = os.path.join(log_dir, f"shadow_{tag}.csv")
        sh_log = pd.read_csv(sh_path) if os.path.exists(sh_path) else pd.DataFrame(columns=PRED_COLS)
        try:
            sp = pipeline.predict_upcoming(df, as_of=pd.Timestamp(now), version_name=shadow)["predictions"]
            sh_new = _new_rows(sp, meta, sh_log, now, stamp, data_sha, league, "gölge (aday, yayınlanmaz)")
            if len(sh_new):
                sh_log = pd.concat([sh_log, sh_new], ignore_index=True)
            run_row["shadow_predictions"] = len(sh_new)
        except Exception as e:  # noqa: BLE001
            run_row["shadow_error"] = f"{type(e).__name__}: {e}"
        sh_log.to_csv(sh_path, index=False)
    log.to_csv(pred_path, index=False)
    runs = pd.read_csv(runs_path) if os.path.exists(runs_path) else pd.DataFrame(columns=list(run_row))
    pd.concat([runs, pd.DataFrame([run_row])], ignore_index=True).to_csv(runs_path, index=False)

    summary = score(log, df, status_of=lambda _l: incumbent_status(league))
    sh_path = os.path.join(log_dir, f"shadow_{tag}.csv")
    if os.path.exists(sh_path):
        summary["gölge"] = shadow_compare(log, pd.read_csv(sh_path), df)
    runs_all = pd.read_csv(runs_path)
    since = pd.Timestamp(runs_all["run_at"].iloc[0]).tz_convert("UTC")
    summary["kaçırılan_maçlar"] = missed(log, df, since)
    summary["günlük_başlangıcı"] = since.isoformat()
    summary.update({"lig": league, "son_çalıştırma": run_row, "yürürlükteki_sürüm": incumbent_for(league),
                    "sürüm_durumu": incumbent_status(league)})
    if collect is not None:
        collect[div] = (log.assign(league=league, model_status=incumbent_status(league)), df)
    json.dump(summary, open(os.path.join(log_dir, f"summary_{tag}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return summary


def run_all(log_dir: str, divs=None, cache_dir: str | None = None, now: datetime | None = None) -> dict:
    """Bir lig hata verirse diğerleri yine çalışır; hata özete yazılır."""
    now = now or datetime.now(timezone.utc)
    cp = os.path.join(cache_dir, "fixtures.csv") if cache_dir else None
    try:
        fixtures = _get(BASE + "fixtures.csv")
    except RuntimeError:  # indirme izni yok: haftalık önbellek kopyası varsa o, yoksa yeni maç önü kayıt üretilmez
        fixtures = open(cp, encoding="utf-8").read() if cp and os.path.exists(cp) else "Div,Date,Time,HomeTeam,AwayTeam\n"
    out, collect = {}, {}
    for div in divs or DEFAULT_DIVS:
        try:
            out[div] = run(log_dir, now=now, cache_dir=cache_dir, div=div, fixtures=fixtures, collect=collect)
        except Exception as e:  # noqa: BLE001 — günlükte görünür olsun, diğer ligleri durdurmasın
            out[div] = {"lig": fd.LEAGUE_NAMES.get(div, div), "hata": f"{type(e).__name__}: {e}"}
    json.dump(out, open(os.path.join(log_dir, "summary_all.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    try:
        overall = aggregate(collect)
    except Exception as e:  # noqa: BLE001
        overall = {"hata": f"{type(e).__name__}: {e}"}
    overall["güncellendi"] = now.isoformat(timespec="seconds")
    json.dump(overall, open(os.path.join(log_dir, "evaluation_all.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


def score(log: pd.DataFrame, df: pd.DataFrame, status_of=None) -> dict:
    out = evaluate(log, df, status_of=status_of)
    out["not"] = ("Betimleyici izleme. Biçimsel karşılaştırma yalnızca ön kayıtlı ara noktada yapılır; "
                  "ara sonuçlara bakarak sürüm değiştirilmez.")
    return out


def shadow_compare(log: pd.DataFrame, sh: pd.DataFrame, df: pd.DataFrame) -> dict:
    """Aynı maçlarda (her ikisinin de ilk tahmini kayıtlı ve sonuçlanmış) aday − yürürlükteki RPS farkı.
    Betimleyici: karar yalnızca preregistration_forward.md'deki ara noktada verilir."""
    out = {"model": str(sh["model"].iloc[0]) if len(sh) else None, "kayıtlı": int(len(sh))}
    played = df[df["match_status"] == "oynandı"].copy()
    played["key"] = pair_key(played)
    res = played.drop_duplicates("key").set_index("key")
    a, b = log.assign(key=pair_key(log)), sh.assign(key=pair_key(sh))
    common = a.merge(b, on="key", suffixes=("_y", "_g"))
    common = common[common["key"].isin(res.index)]
    out["ortak_sonuçlanan"] = int(len(common))
    if len(common):
        y = outcome(res.loc[common["key"], "home_goals"], res.loc[common["key"], "away_goals"])
        ra = rps(common[["p_home_y", "p_draw_y", "p_away_y"]].to_numpy(float), y)
        rb = rps(common[["p_home_g", "p_draw_g", "p_away_g"]].to_numpy(float), y)
        out.update({"yürürlükteki_rps": round(float(ra.mean()), 5), "aday_rps": round(float(rb.mean()), 5),
                    "fark_aday_eksi_yürürlükteki": round(float((rb - ra).mean()), 5)})
    return out


def aggregate(collect: dict) -> dict:
    """Tüm liglerin günlüklerini birleştirip genel değerlendirme (lig, model, sürüm durumu kırılımlı)."""
    if not collect:
        return {}
    log = pd.concat([lg for lg, _ in collect.values()], ignore_index=True)
    res = pd.concat([d for _, d in collect.values()], ignore_index=True)
    return score(log, res)


if __name__ == "__main__":
    divs = [d.strip() for d in os.environ.get("FORWARD_DIVS", ",".join(DEFAULT_DIVS)).split(",") if d.strip()]
    s = run_all(os.environ.get("LOG_DIR", os.path.join(ROOT, "forward_log")), divs, cache_dir=os.environ.get("CACHE_DIR"))
    print(json.dumps(s, ensure_ascii=False, indent=1))
    if SKIPPED:
        print("önbellekte olmadığı için atlanan sezon dosyaları (indirme kapalı):", ", ".join(SKIPPED))
    if all("hata" in v for v in s.values()):
        sys.exit(1)
