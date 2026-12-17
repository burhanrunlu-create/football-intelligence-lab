"""Günlük kör tahmin ve performans testi.

Kullanım:
  python research/day_test.py freeze 2026-12-12 [--cutoff 2026-12-12T19:54:00Z]
      O günün kapsamdaki bütün maçları için tahminleri SABİTLER (research/daily_tests/<gün>/snapshot.json + SHA-256).
      * Maç önü kayıtlı tahminler (prospective-log dalındaki günlükler; kayıt zamanı < başlama) aynen kopyalanır.
      * Her maç için ayrıca mevcut modelle tahmin üretilir. Girdi: yalnızca o günden ÖNCEKİ sonuçlar (o gün ve sonrası
        veriden zorla silinir) ve fixtures.csv'deki maç önü piyasa oranları (dosya zamanı kaydedilir).
        - Kesit anında başlamamış maç → "maç önü kayıt (kesit)" — gerçek maç önü tahmindir.
        - Kesit anında başlamış/bitmiş maç → "sonradan üretilmiş kör tahmin" — ayrı raporlanır.
  python research/day_test.py evaluate [LOG_DIR]
      Sabitlenmiş bütün günleri, kaynakta yayımlanmış sonuçlarla değerlendirir; sonucu olmayan maçlar "bekliyor" kalır.
      Çıktı: <gün>/report.json ve LOG_DIR/bulletin/daily_tests.json (Geçmiş Performans ekranı).
Sonuç veya oran uydurulmaz; sabitlenmiş dosya sonradan değiştirilmez (SHA-256 her değerlendirmede denetlenir).
"""
from __future__ import annotations

import glob
import hashlib
import io
import json
import math
import os
import re
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import bulletin_run as br  # noqa: E402
from futbol_lab.bulletin import RESULT_TYPES, build_selections, league_matches, market_odds_from_fixtures, settle  # noqa: E402
from futbol_lab.schema import normalize  # noqa: E402
from futbol_lab.sources import football_data as fd  # noqa: E402
from futbol_lab.sources import football_data_org as fo  # noqa: E402
from futbol_lab.sources import odds_api as oa  # noqa: E402
from futbol_lab import results_feed as rf  # noqa: E402
from futbol_lab.sources import wikipedia_results as wr  # noqa: E402
from futbol_lab import postmortem as pm  # noqa: E402

TESTS = os.path.join(HERE, "daily_tests")
LOG_URL = "https://raw.githubusercontent.com/burhanrunlu-create/football-intelligence-lab/prospective-log/"
# Raporlanan türler (yalnızca doğrulanmış olanlar tahmin edilir; KG doğrulanmadı → test edilmez)
FAMILIES = {"Maç sonucu": lambda s: s in ("MS 1", "MS X", "MS 2"), "Çifte şans": lambda s: s.startswith("ÇŞ"),
            "İlk yarı sonucu": lambda s: s in ("İY 1", "İY X", "İY 2"), "Toplam gol": lambda s: s[0].isdigit(),
            "İlk/ikinci yarı gol": lambda s: s.startswith(("İY 1,5", "2Y")), "Takım golleri": lambda s: s.startswith(("Ev ", "Dep ")),
            "Karşılıklı gol": lambda s: s.startswith("KG")}


def family(sel: str) -> str:
    return next((k for k, f in FAMILIES.items() if f(sel)), "diğer")


def sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def read_log(name: str, log_dir: str | None):
    try:
        if log_dir and os.path.exists(os.path.join(log_dir, name)):
            return pd.read_csv(os.path.join(log_dir, name))
        txt, _ = br.get(LOG_URL + name)
        return pd.read_csv(io.StringIO(txt))
    except Exception:  # noqa: BLE001
        return pd.DataFrame()


def freeze(day: str, cutoff: str, log_dir: str | None = None, base_dir: str = TESTS) -> str:
    out_dir = os.path.join(base_dir, day)
    path = os.path.join(out_dir, "snapshot.json")
    if os.path.exists(path):
        raise SystemExit(f"{path} zaten var: sabitlenmiş tahminler değiştirilmez.")
    cut = pd.Timestamp(cutoff).tz_convert("UTC") if pd.Timestamp(cutoff).tzinfo else pd.Timestamp(cutoff, tz="UTC")
    d0 = pd.Timestamp(day, tz="UTC")
    validation = br.load_validation()
    fxs = br.load_fixtures()  # football-data.co.uk fixtures.csv (oranlar) + football-data.org (işçi önbelleği)
    fx_text = fxs["fx_text"]
    fx_time = pd.Timestamp(fxs["fx_mod"]).tz_convert("UTC") if fxs["fx_mod"] else None
    fx = pd.read_csv(io.StringIO(fx_text))
    fx["_d"] = pd.to_datetime(fx["Date"], dayfirst=True, errors="coerce")
    fx_day = fx[fx["_d"].dt.strftime("%Y-%m-%d") == day]
    d1 = d0 + pd.Timedelta(days=1)
    fd_divs = {m["div"] for m in fxs["fd"] if m.get("div") in fo.COMP_OF and m.get("durum") == "başlamadı"
               and d0 <= pd.Timestamp(m["başlama"]) < d1}
    try:  # The Odds API (işçi önbelleği): fikstürde olmayan maçlar ve daha yeni oranlar
        odds_api = oa.fetch()
    except Exception:  # noqa: BLE001
        odds_api = None
    odds_divs = {lg.get("div") for lg in (odds_api or {}).get("ligler", {}).values()
                 if any(d0 <= pd.Timestamp(m["başlama"]) < d1 for m in lg.get("maçlar", []))}
    matches, ids_by_key, cov, src_rep, api_rows = [], {}, {}, {}, []
    leak_rows = 0
    for div in sorted(set(fx_day["Div"].dropna()) | fd_divs | {d for d in odds_divs if d}):
        name = fd.LEAGUE_NAMES.get(div)
        if not name:
            cov[div] = "kapsam dışı (lig tanımı yok)"
            continue
        hist = br.history_texts(div, datetime.now(timezone.utc), os.path.join(ROOT, "data", "raw"))
        hist, sub, src_rep[name] = br.div_inputs(div, hist, fxs, d0, d1)  # sızıntı yok: yalnızca o günün başlamamış maçları eklenir
        if odds_api:
            sub, src_rep[name]["fikstür_the_odds_api"] = oa.add_fixtures(sub, odds_api, div, hist, d0, d1)
        df = fd.convert_auto(hist + [sub])
        dt = pd.to_datetime(df["kickoff"], utc=True, errors="coerce")
        # Sızıntı koruması: test gününe ait ya da sonrası hiçbir sonuç/maç içi istatistik girdi olamaz.
        leak = (dt >= d0) & df["home_goals"].notna()
        leak_rows += int(leak.sum())
        stat = [c for c in df.columns if c.startswith(("ht_", "home_", "away_", "close_")) and c not in ("home_team", "away_team")]
        df.loc[leak, stat] = np.nan
        ms = [m for m in league_matches(df, d0, validation, horizon_days=1) if str(m["başlama"]).startswith(day)]
        played = normalize(df)
        if odds_api:
            api_rows.append(oa.rows_for_div(odds_api, div, sorted(set(played.home_team) | set(played.away_team)))[0])
        for r in played[played["home_goals"].isna()].itertuples():
            ids_by_key[(div, r.home_team, r.away_team)] = r.match_id
        matches += ms
        cov[name] = f"{len(ms)} maç"
    if not matches:
        raise SystemExit(f"{day}: kapsamdaki liglerde değerlendirilebilir maç yok; sabitleme yapılmadı.")
    for m in matches:
        m["başlama_utc"] = br.uk_to_utc(m["başlama"])
    api_df = pd.concat(api_rows, ignore_index=True) if api_rows else None
    odds = market_odds_from_fixtures(oa.merge(fx, api_df), ids_by_key, fx_time.isoformat() if fx_time is not None else None)
    sels, hidden = build_selections(matches, validation, odds, cut.isoformat())
    by_match = {}
    for s in sels:
        by_match.setdefault(s["match_id"], []).append({k: s[k] for k in ("seçenek", "olasılık", "piyasa_oranı", "piyasa_olasılığı", "ana_liste", "model", "belirsizlik_düzeyi", "veri_yeterliliği")})
    # Maç önü kayıtlı tahminler (değiştirilmeden)
    pre = {}
    S = read_log("bulletin_selections.csv", log_dir)
    if len(S):
        S = S[S["başlama"].astype(str).str.startswith(day)]
        for r in S.itertuples():
            ko = pd.Timestamp(br.uk_to_utc(r.başlama))
            if pd.Timestamp(r.kaydedildi) < ko:
                pre.setdefault(r.match_id, {"bülten": []})["bülten"].append({"seçenek": r.seçenek, "olasılık": r.olasılık, "piyasa_oranı": None if pd.isna(r.piyasa_oranı) else r.piyasa_oranı,
                                                                              "kaydedildi": r.kaydedildi})
    for f in sorted(glob.glob(os.path.join(log_dir, "predictions_*.csv"))) if log_dir else []:
        P = pd.read_csv(f)
        P = P[P["kickoff"].astype(str).str.startswith(day)]
        for r in P.itertuples():
            if pd.Timestamp(r.predicted_at) < pd.Timestamp(r.kickoff):
                pre.setdefault(r.match_id, {}).setdefault("ileriye_dönük_1x2", []).append(
                    {"model": r.model, "p": [r.p_home, r.p_draw, r.p_away], "oran": [r.odds_home, r.odds_draw, r.odds_away], "kaydedildi": r.predicted_at})
    C = read_log("bulletin_coupons.csv", log_dir)
    coupons = []
    if len(C):
        for r in C[C["tarih"] == day].itertuples():
            legs = json.loads(r.ayaklar)
            coupons.append({"kaydedildi": r.kaydedildi, "hedef": r.hedef_oran, "toplam_oran": r.toplam_oran, "birleşik_olasılık": r.birleşik_olasılık,
                            "ayaklar": [{k: l.get(k) for k in ("match_id", "ev", "deplasman", "başlama", "seçenek", "olasılık", "piyasa_oranı")} for l in legs],
                            "maç_önü": all(pd.Timestamp(r.kaydedildi) < pd.Timestamp(br.uk_to_utc(l["başlama"])) for l in legs)})
    rows = []
    for m in matches:
        ko = pd.Timestamp(m["başlama_utc"])
        status = "başlamadı" if cut < ko else ("bitmiş olmalı" if cut >= ko + pd.Timedelta(minutes=115) else "oynanıyor olabilir")
        rows.append({"match_id": m["match_id"], "lig": m["lig"], "sezon": m.get("sezon"), "ev": m["ev"], "deplasman": m["deplasman"], "başlama_utc": m["başlama_utc"],
                     "kesitteki_durum": status,
                     "tahmin_türü": "maç önü kayıt (kesit)" if status == "başlamadı" else "sonradan üretilmiş kör tahmin",
                     "veri_yeterliliği": m["veri_yeterliliği"], "model_1x2": m.get("lig_sürümü"),
                     "seçenekler": by_match.get(m["match_id"], []), "skor": m.get("skor"), "gölge": m.get("gölge"),
                     "maç_önü_kayıtlar": pre.get(m["match_id"], {})})
    snap = {"gün": day, "kesit_utc": cut.isoformat(), "oluşturuldu_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "kod": os.popen(f"git -C {ROOT} rev-parse --short=12 HEAD").read().strip(),
            "girdi": {"fixtures_csv_zamanı": fx_time.isoformat() if fx_time is not None else None, "fixtures_sha256": hashlib.sha256(fx_text.encode()).hexdigest()[:16],
                      "football-data.org_alındı": fxs["fd_alındı"], "kaynak_hataları": fxs["hatalar"], "lig_kaynak_raporu": src_rep,
                      "geçmiş_sonuçlar": "football-data.co.uk sezon dosyaları + sezon dosyasında henüz olmayan son sonuçlar (football-data.org, yalnızca skor/ilk yarı); test günü ve sonrasına ait sonuç girdiden silindi",
                      "silinen_test_günü_sonucu": leak_rows},
            "kapsam": cov, "doğrulanmayan_türler": hidden["doğrulanmayan_türler"], "maçlar": rows, "kayıtlı_kuponlar": coupons,
            "not": "Tahminler bu dosyada sabittir. 'sonradan üretilmiş kör tahmin'ler maç sırasında/sonrasında, yalnızca maç önü verilerle üretilmiştir; gerçek maç önü kayıtlarla ayrı raporlanır."}
    os.makedirs(out_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=1, default=str)
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    open(os.path.join(out_dir, "snapshot.sha256"), "w").write(digest + "  snapshot.json\n")
    return digest


# ---------------- değerlendirme ----------------
def results_for(snap: dict, feed: dict | None = None):
    """Sonuçlar tahminlerden AYRI toplanır: (1) football-data.co.uk sezon dosyaları, (2) canlı işçinin /results ucu
    (izinli ek kaynaklar). Döner: çözümleyici fonksiyon (div, ev, dep) → kayıt ya da None, ve kaynak özeti."""
    day = snap["gün"]
    divs = sorted({m["match_id"].split("-")[0] for m in snap["maçlar"]})
    base, now = [], datetime.now(timezone.utc).isoformat(timespec="seconds")
    teams, earlier, ctx = {}, set(), {"form": {}, "lig_ort": {}}
    for div in divs:
        try:
            hist = br.history_texts(div, datetime.now(timezone.utc), os.path.join(ROOT, "data", "raw"))[-1:]
            df = normalize(fd.convert_auto(hist))
            teams[div] = sorted(set(df["home_team"]) | set(df["away_team"]))
            played = df[df["home_goals"].notna()]
            earlier |= {(div, a, b) for a, b, k in zip(played["home_team"], played["away_team"], played["kickoff"].astype(str)) if k[:10] < day}
            before = played[played["kickoff"].astype(str).str[:10] < day].sort_values("kickoff")
            ctx["form"].update(team_form(div, before))
            sot = (before["home_sot"].astype(float) + before["away_sot"].astype(float)).dropna()
            ctx["lig_ort"][div] = {"sot_total": float(sot.mean()) if len(sot) else None}
            df = df[df["home_goals"].notna() & (df["kickoff"].astype(str).str[:10] == day)]
            for r in df.itertuples():
                g = lambda c: None if pd.isna(getattr(r, c, None)) else float(getattr(r, c))  # noqa: E731
                base.append({"div": div, "ev": r.home_team, "deplasman": r.away_team, "ms": [int(r.home_goals), int(r.away_goals)], "alındı": now,
                             "iy": None if pd.isna(r.ht_home_goals) else [int(r.ht_home_goals), int(r.ht_away_goals)],
                             "ist": {k: g(k) for k in ("home_shots", "away_shots", "home_sot", "away_sot", "home_corners", "away_corners", "home_red", "away_red")}
                                    | {"close_odds": [g("close_home"), g("close_draw"), g("close_away")]}})
        except Exception:  # noqa: BLE001
            continue
    if feed is None:
        feed = rf.fetch_worker(br.LIVE_URL)
    b, fm = rf.combine(day, base, feed)
    fm = list(fm) + wiki_matches(snap, teams, earlier)
    info = {"football-data.co.uk": len(base), "işçi_/results+Wikipedia": len(fm), "Wikipedia": sum(1 for m in fm if m["kaynaklar"][0]["kaynak"].startswith("Wikipedia")), "işçi_kaynak_durumu": ((feed.get("günler", {}).get(day) or {}).get("kaynak_durumu")), "işçi_hatası": feed.get("hata")}
    return (lambda div, ev, dep: rf.resolve(day, div, ev, dep, b, fm)), info, ctx


def team_form(div: str, played: pd.DataFrame) -> dict:
    """Takım başına maç önü form: son 5 maç ve sezon geneli maç başı puan (yalnızca test gününden önceki maçlar)."""
    rows = []
    for r in played.itertuples():
        hg, ag = int(r.home_goals), int(r.away_goals)
        rows += [(r.home_team, 3 if hg > ag else 1 if hg == ag else 0), (r.away_team, 3 if ag > hg else 1 if hg == ag else 0)]
    out = {}
    for t in {x for x, _ in rows}:
        pts = [p for x, p in rows if x == t]
        if len(pts) >= 6:
            out[(div, t)] = {"son5_ppg": sum(pts[-5:]) / 5, "sezon_ppg": sum(pts) / len(pts)}
    return out


def wiki_matches(snap: dict, teams: dict, earlier: set) -> list:
    """Wikipedia sonuç tabloları (CC BY-SA). Tabloda tarih olmadığı için yalnızca test gününün maçı için ve şu koşullarda kullanılır:
    maç en az 2,5 saat önce başlamış olmalı; aynı ev–deplasman eşleşmesinin daha önce oynanmış bir sonucu bulunmamalı (çift devreli
    ligde tablo hücresi o maça aittir); takım adları lig düzeyinde birebir eşlenmeli. İlk yarı skoru yoktur."""
    day, now = snap["gün"], pd.Timestamp.now(tz="UTC")
    due = {(m["match_id"].split("-")[0], m["ev"], m["deplasman"]) for m in snap["maçlar"] if pd.Timestamp(m["başlama_utc"]) + pd.Timedelta(hours=2.5) <= now}
    divs = sorted({d for d, _, _ in due if d in wr.LEAGUE_TITLES})
    if not divs:
        return []
    try:
        W = wr.all_results(int(snap["maçlar"][0].get("sezon", "2026/2027")[:4]), divs)
    except Exception as e:  # noqa: BLE001
        print("Wikipedia okunamadı:", e)
        return []
    out, t = [], datetime.now(timezone.utc).isoformat(timespec="seconds")
    for div, r in W.items():
        src = sorted({x for m in r["maçlar"] for x in (m["ev"], m["deplasman"])})
        tm = rf.team_map(teams.get(div, []), src)
        for m in r["maçlar"]:
            key = (div, tm.get(m["ev"]), tm.get(m["deplasman"]))
            if key in due and key not in earlier:
                out.append({"div": div, "başlama": day, "ev": key[1], "deplasman": key[2], "ms": m["ms"], "iy": None, "çelişki": False,
                            "kaynaklar": [{"kaynak": "Wikipedia (CC BY-SA)", "alındı": t, "sayfa": r.get("kaynak_sayfa"), "revizyon": r.get("revizyon")}]})
    return out


def as_row(rec: dict) -> dict:
    return {"home_goals": rec["ms"][0], "away_goals": rec["ms"][1],
            "ht_home_goals": rec["iy"][0] if rec.get("iy") else np.nan, "ht_away_goals": rec["iy"][1] if rec.get("iy") else np.nan}


def bins_table(rows, key, edges, label):
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        g = [r for r in rows if r[key] is not None and lo <= r[key] < hi]
        if g:
            out.append({label: f"{lo:g}–{hi:g}" if hi < 100 else f"{lo:g}+", "n": len(g), "ort_olasılık": round(float(np.mean([r["olasılık"] for r in g])), 3),
                        "gerçekleşme": round(float(np.mean([r["y"] for r in g])), 3)})
    return out


def summarize(rows: list) -> dict:
    if not rows:
        return {"n": 0}
    p = np.array([r["olasılık"] for r in rows], float); y = np.array([r["y"] for r in rows], float)
    return {"n": len(rows), "başarılı": int(y.sum()), "başarısız": int(len(y) - y.sum()), "isabet": round(float(y.mean()), 3), "ort_olasılık": round(float(p.mean()), 3),
            "Brier": round(float(((p - y) ** 2).mean()), 4), "log_loss": round(float(-np.mean(y * np.log(np.clip(p, 1e-9, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-9, 1)))), 4)}


def evaluate_day(day_dir: str, feed: dict | None = None) -> dict:
    path = os.path.join(day_dir, "snapshot.json")
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    expected = open(os.path.join(day_dir, "snapshot.sha256")).read().split()[0]
    snap = json.load(open(path, encoding="utf-8"))
    resolve0, src_info, ctx = results_for(snap, feed)
    # Daha önce doğrulanmış sonuçlar korunur: bir kaynak sonradan erişilemez olursa (ör. indirme izni durdurulduysa)
    # sonuçlanmış maç yeniden "bekliyor"a düşmez. Yalnızca sonuç verisi; tahminlere dokunulmaz.
    prev = {}
    try:
        for e in json.load(open(os.path.join(day_dir, "report.json"), encoding="utf-8")).get("maçlar", []):
            mm = re.match(r"(\d+)-(\d+)(?: \(İY (\d+)-(\d+)\))?", e.get("sonuç") or "") if e.get("durum") == "sonuçlandı" else None
            if mm:
                prev[(e["ev"], e["deplasman"])] = {"ms": [int(mm[1]), int(mm[2])], "iy": [int(mm[3]), int(mm[4])] if mm[3] else None, "çelişki": False,
                                                   "kaynaklar": e.get("sonuç_kaynakları", []) + [{"kaynak": "önceki değerlendirmeden korundu"}], "ist": None}
    except (OSError, ValueError):
        pass

    def resolve(div, ev, dep):
        return resolve0(div, ev, dep) or prev.get((ev, dep))
    conflicts = []
    per_match, all_rows, groups = [], [], {}
    mo_1x2 = {"model": [], "piyasa": []}
    score = {"maç_sonu": [], "ilk_yarı": []}
    for m in snap["maçlar"]:
        entry = {k: m[k] for k in ("lig", "ev", "deplasman", "başlama_utc", "tahmin_türü")}
        entry["tahmin_oluşturuldu"] = snap["kesit_utc"]
        rec = resolve(m["match_id"].split("-")[0], m["ev"], m["deplasman"])
        if rec is None:
            entry["durum"] = "sonuç bekleniyor (izinli kaynaklarda henüz yok)"
            per_match.append(entry)
            continue
        entry["sonuç_kaynakları"] = rec["kaynaklar"]
        if rec["çelişki"]:
            entry["durum"] = "kaynaklar çelişkili — değerlendirilmedi"
            conflicts.append(f'{m["ev"]}–{m["deplasman"]}')
            per_match.append(entry)
            continue
        r = as_row(rec)
        hg, ag = int(r["home_goals"]), int(r["away_goals"])
        ht = None if pd.isna(r.get("ht_home_goals")) else (int(r["ht_home_goals"]), int(r["ht_away_goals"]))
        entry.update({"durum": "sonuçlandı", "sonuç": f"{hg}-{ag}" + (f" (İY {ht[0]}-{ht[1]})" if ht else "")})
        div = m["match_id"].split("-")[0]
        pv0 = {s["seçenek"]: s for s in m["seçenekler"]}
        ist = dict(rec.get("ist") or {})
        ist["open_odds"] = [(pv0.get(k) or {}).get("piyasa_oranı") for k in ("MS 1", "MS X", "MS 2")]
        ist["goals"] = [hg, ag]
        fe, fd_ = ctx["form"].get((div, m["ev"])), ctx["form"].get((div, m["deplasman"]))
        form = {"ev_son5_ppg": fe["son5_ppg"], "ev_sezon_ppg": fe["sezon_ppg"], "dep_son5_ppg": fd_["son5_ppg"], "dep_sezon_ppg": fd_["sezon_ppg"]} if fe and fd_ else None

        def why(x):
            a = pm.analyse(x["seçenek"], x["olasılık"], x.get("piyasa_olasılığı"), m["veri_yeterliliği"], ist, form, ctx["lig_ort"].get(div))
            return a["ana_neden"], a["bulgular"]
        if ist.get("home_sot") is not None:
            entry["maç_istatistikleri"] = {"isabetli şut": f'{int(ist["home_sot"])}–{int(ist["away_sot"])}', "şut": f'{int(ist["home_shots"] or 0)}–{int(ist["away_shots"] or 0)}',
                                           "korner": f'{int(ist["home_corners"] or 0)}–{int(ist["away_corners"] or 0)}', "kırmızı": f'{int(ist["home_red"] or 0)}–{int(ist["away_red"] or 0)}'}
        evals = []
        for s in m["seçenekler"]:
            y = settle(s["seçenek"], r)
            if y is None:
                continue
            row = {**s, "y": int(y), "aile": family(s["seçenek"]), "lig": m["lig"], "tahmin_türü": m["tahmin_türü"], "ev": m["ev"], "deplasman": m["deplasman"], "sonuç": entry["sonuç"]}
            if not y:
                row["olası_neden"], row["bulgular"] = why(row)
            evals.append(row)
        # Modelin "tahmini": 1X2 / İY 1X2 / çifte şansta en olası seçenek; iki yönlü (alt/üst, takım golü, İY gol) seçeneklerde olasılığı > %50 olan taraf.
        for fam in ("Maç sonucu", "İlk yarı sonucu", "Çifte şans"):
            g = [e for e in evals if e["aile"] == fam]
            if g:
                max(g, key=lambda e: e["olasılık"])["tahmin"] = True
        for e in evals:
            if e["aile"] not in ("Maç sonucu", "İlk yarı sonucu", "Çifte şans") and e["olasılık"] > 0.5:
                e["tahmin"] = True
        all_rows += evals
        # 1X2 olasılık vektörü: RPS / piyasa karşılaştırması
        pv = {s["seçenek"]: s for s in m["seçenekler"]}
        if all(k in pv for k in ("MS 1", "MS X", "MS 2")):
            P = np.array([pv[k]["olasılık"] for k in ("MS 1", "MS X", "MS 2")])
            Y = np.eye(3)[0 if hg > ag else 1 if hg == ag else 2]
            rps = float(((np.cumsum(P)[:2] - np.cumsum(Y)[:2]) ** 2).sum() / 2)
            mo_1x2["model"].append((rps, float(-np.log(max(P @ Y, 1e-9))), float(((P - Y) ** 2).sum()), m["tahmin_türü"]))
            if all(pv[k].get("piyasa_olasılığı") is not None for k in ("MS 1", "MS X", "MS 2")):
                Q = np.array([pv[k]["piyasa_olasılığı"] for k in ("MS 1", "MS X", "MS 2")])
                mo_1x2["piyasa"].append((rps, float(((np.cumsum(Q)[:2] - np.cumsum(Y)[:2]) ** 2).sum() / 2), float(-np.log(max(P @ Y, 1e-9))), float(-np.log(max(Q @ Y, 1e-9))), m["tahmin_türü"]))
            entry["model_1x2"] = {k: round(pv[k]["olasılık"], 3) for k in ("MS 1", "MS X", "MS 2")}
            entry["piyasa_1x2_oranları"] = [pv[k].get("piyasa_oranı") for k in ("MS 1", "MS X", "MS 2")]
            best = max(("MS 1", "MS X", "MS 2"), key=lambda k: pv[k]["olasılık"])
            entry["model_tahmini"] = best
            entry["olasılık"] = round(pv[best]["olasılık"], 3)
            entry["başarılı"] = bool(settle(best, r))
            if not entry["başarılı"]:
                entry["olası_neden"], entry["bulgular"] = why(pv[best])
        sk = m.get("skor") or {}
        if sk.get("maç_sonu_ilk3"):
            real = f"{hg}-{ag}"
            t3 = [x["skor"] for x in sk["maç_sonu_ilk3"]]
            score["maç_sonu"].append((real == t3[0], real in t3, sk["maç_sonu_ilk3"][0]["olasılık"], sum(x["olasılık"] for x in sk["maç_sonu_ilk3"]), m["tahmin_türü"]))
            entry["skor_ilk3"] = t3
            if ht and sk.get("ilk_yarı_ilk3"):
                rh = f"{ht[0]}-{ht[1]}"
                h3 = [x["skor"] for x in sk["ilk_yarı_ilk3"]]
                score["ilk_yarı"].append((rh == h3[0], rh in h3, sk["ilk_yarı_ilk3"][0]["olasılık"], sum(x["olasılık"] for x in sk["ilk_yarı_ilk3"]), m["tahmin_türü"]))
        entry["türler"] = {f: summarize([e for e in evals if e["aile"] == f]) for f in sorted({e["aile"] for e in evals})}
        # maç önü kayıtlı (bülten / ileriye dönük) tahminlerin ayrı değerlendirmesi
        pre = m.get("maç_önü_kayıtlar") or {}
        if pre.get("bülten"):
            entry["maç_önü_bülten"] = [{**x, "y": settle(x["seçenek"], r)} for x in pre["bülten"]]
        if pre.get("ileriye_dönük_1x2"):
            entry["maç_önü_1x2"] = [{**x, "doğru": int(np.argmax(x["p"])) == (0 if hg > ag else 1 if hg == ag else 2)} for x in pre["ileriye_dönük_1x2"]]
        per_match.append(entry)
    def sc(lst):
        if not lst:
            return {"n": 0}
        a = np.array([x[:4] for x in lst], float)
        return {"n": len(lst), "birinci_skor_isabeti": round(float(a[:, 0].mean()), 3), "birinci_skor_ort_olasılık": round(float(a[:, 2].mean()), 3),
                "ilk_üç_kapsama": round(float(a[:, 1].mean()), 3), "ilk_üç_ort_olasılık": round(float(a[:, 3].mean()), 3)}
    pre_rows = [{"olasılık": x["olasılık"], "y": x["y"]} for e in per_match for x in e.get("maç_önü_bülten", []) if x["y"] is not None]
    coup = []
    for c in snap["kayıtlı_kuponlar"]:
        ys = []
        for l in c["ayaklar"]:
            rec = resolve(l["match_id"].split("-")[0], l["ev"], l["deplasman"]) if str(l["başlama"])[:10] == snap["gün"] else None
            ys.append(None if rec is None or rec["çelişki"] else settle(l["seçenek"], as_row(rec)))
        coup.append({**{k: c[k] for k in ("kaydedildi", "hedef", "toplam_oran", "birleşik_olasılık", "maç_önü")},
                     "sonuç": "tuttu" if all(v == 1 for v in ys) else "tutmadı" if any(v == 0 for v in ys) else "bekliyor",
                     "ayaklar": [{**{k: l[k] for k in ("ev", "deplasman", "seçenek", "piyasa_oranı")}, "y": v} for l, v in zip(c["ayaklar"], ys)]})
    m1 = mo_1x2["model"]
    picks = [r for r in all_rows if r.get("tahmin")]
    rep = {"gün": snap["gün"], "kesit_utc": snap["kesit_utc"], "değerlendirildi_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "bütünlük": "SHA-256 eşleşti; sabitlenmiş tahminler değişmedi" if digest == expected else "UYARI: snapshot.json değişmiş!",
           "maç": len(snap["maçlar"]), "sonuçlanan_maç": sum(e["durum"] == "sonuçlandı" for e in per_match),
           "sonuç_kaynakları": src_info, "çelişkili_maçlar": conflicts,
           "gerçek_maç_önü_vs_sonradan": {"maç önü kayıt": sum(e["tahmin_türü"].startswith("maç önü") and e["durum"] == "sonuçlandı" for e in per_match),
                                           "sonradan üretilmiş kör tahmin": sum(e["tahmin_türü"].startswith("sonradan") and e["durum"] == "sonuçlandı" for e in per_match)},
           "tahminler": summarize(picks),
           "tüm_seçenekler_olasılık_puanı": summarize(all_rows),
           "açıklama": "'tahminler': modelin her pazarda öne çıkardığı taraf (1X2'de en olası sonuç, alt/üstte olasılığı %50'yi aşan taraf). İsabet oranı bunlardan hesaplanır. Brier/log-loss ayrıca bütün seçenek olasılıkları üzerinden verilir.",
           "tahmin_türüne_göre": {t: summarize([r for r in picks if r["tahmin_türü"] == t]) for t in sorted({r["tahmin_türü"] for r in picks})},
           "oranlı_tercihler(ana liste)": summarize([r for r in all_rows if r.get("ana_liste")]),
           "sonuç_türüne_göre": {f: summarize([r for r in picks if r["aile"] == f]) for f in FAMILIES},
           "lige_göre": {l: summarize([r for r in picks if r["lig"] == l]) for l in sorted({r["lig"] for r in picks})},
           "olasılık_aralığı": bins_table(picks, "olasılık", [0, .3, .5, .6, .7, .8, .9, 1.01], "aralık"),
           "oran_aralığı": bins_table([r for r in picks if r.get("piyasa_oranı")], "piyasa_oranı", [1.0, 1.3, 1.5, 1.8, 2.2, 3.0, 5.0, 100], "oran"),
           "kalibrasyon_tüm_seçenekler": bins_table(all_rows, "olasılık", [0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.01], "aralık"),
           "maç_sonucu_1x2": {"n": len(m1), "RPS": round(float(np.mean([x[0] for x in m1])), 4) if m1 else None,
                               "log_loss": round(float(np.mean([x[1] for x in m1])), 4) if m1 else None, "Brier(3 sınıf)": round(float(np.mean([x[2] for x in m1])), 4) if m1 else None},
           "piyasa_referansı": {"n": len(mo_1x2["piyasa"]), "model_RPS": round(float(np.mean([x[0] for x in mo_1x2["piyasa"]])), 4) if mo_1x2["piyasa"] else None,
                                "piyasa_RPS": round(float(np.mean([x[1] for x in mo_1x2["piyasa"]])), 4) if mo_1x2["piyasa"] else None,
                                "model_log_loss": round(float(np.mean([x[2] for x in mo_1x2["piyasa"]])), 4) if mo_1x2["piyasa"] else None,
                                "piyasa_log_loss": round(float(np.mean([x[3] for x in mo_1x2["piyasa"]])), 4) if mo_1x2["piyasa"] else None},
           "skor": {"maç_sonu": sc(score["maç_sonu"]), "ilk_yarı": sc(score["ilk_yarı"])},
           "maç_önü_kayıtlı_bülten_tahminleri": summarize(pre_rows),
           "kayıtlı_kuponlar": coup,
           "x12_kayıtları": [{"tür": x[3], "RPS": round(x[0], 5), "log_loss": round(x[1], 5), "Brier": round(x[2], 5)} for x in m1],
           "x12_piyasa_kayıtları": [{"tür": x[4], "model_RPS": round(x[0], 5), "piyasa_RPS": round(x[1], 5), "model_log_loss": round(x[2], 5), "piyasa_log_loss": round(x[3], 5)} for x in mo_1x2["piyasa"]],
           "skor_kayıtları": score,
           "seçim_kayıtları": [{"tür": r["tahmin_türü"], "ana_liste": bool(r.get("ana_liste")), "lig": r["lig"], "aile": r["aile"], "seçenek": r["seçenek"], "p": round(r["olasılık"], 4),
                                "q": None if r.get("piyasa_olasılığı") is None else round(r["piyasa_olasılığı"], 4), "oran": r.get("piyasa_oranı"), "y": r["y"],
                                "neden": r.get("olası_neden")} for r in picks],
           "hata_incelemeleri": [{"maç": f'{r["ev"]} – {r["deplasman"]}', "lig": r["lig"], "tahmin": r["seçenek"], "olasılık": round(r["olasılık"], 3),
                                  "oran": r.get("piyasa_oranı"), "sonuç": r["sonuç"], "ana_neden": r["olası_neden"], "bulgular": r.get("bulgular", [])}
                                 for r in sorted([r for r in picks if not r["y"]], key=lambda r: (not r.get("ana_liste"), -r["olasılık"]))[:40]],
           "hata_nedenleri": pd.Series([r.get("olası_neden") for r in picks if not r["y"]]).value_counts().to_dict() if picks else {},
           "test_edilemeyenler": ["Karşılıklı gol: doğrulanmış model yok (onay testinde geçmedi); olasılık üretilmedi ve test edilmedi.",
                                  "Korner ve kart: doğrulanmış model yok.", "Canlı tahminler: canlı veri kaynağı askıda; kayıt yok."],
           "uyarı": "Tek günlük sonuçlar kesin başarı/başarısızlık kanıtı değildir; maçlar ve seçenekler birbirinden bağımsız değildir (aynı maçın birçok seçeneği). Model bu sonuçlara göre değiştirilmez.",
           "maçlar": per_match}
    json.dump(rep, open(os.path.join(day_dir, "report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    return rep


def systematic_scan(reports: list, min_n: int = 30, fdr: float = 0.10) -> dict:
    """Bütün sonuçlanmış model tahminlerinde sistematik yanlılık taraması: her grupta ortalama (olasılık − gerçekleşme).
    Pozitif = model fazla iyimser. Çoklu test: Benjamini–Hochberg (q < %10). Az örnekli gruplar test edilmez, yalnızca listelenir.
    Bulunan sapma modele doğrudan eklenmez: haftalık araştırmada geliştirme verisinde hipotez olarak sınanır."""
    rows = [x for r in reports for x in r.get("seçim_kayıtları", [])]
    if not rows:
        return {"n": 0, "gruplar": []}
    df = pd.DataFrame(rows)
    df["taraf"] = df["seçenek"].map(lambda s: "ev" if s in ("MS 1", "İY 1", "ÇŞ 1X") or s.startswith("Ev ") else "deplasman" if s in ("MS 2", "İY 2", "ÇŞ X2") or s.startswith("Dep ")
                                    else "beraberlik" if s in ("MS X", "İY X") else "üst" if "Üst" in s else "alt" if "Alt" in s else "diğer")
    df["model_piyasa"] = np.where(df["q"].isna(), "piyasa oranı yok", np.where(df["p"] - df["q"].fillna(0) > 0.05, "model piyasadan iyimser (>5 puan)",
                                  np.where(df["q"].fillna(0) - df["p"] > 0.05, "model piyasadan temkinli (>5 puan)", "model ≈ piyasa")))
    df["olasılık_dilimi"] = pd.cut(df["p"], [0, .5, .6, .7, .8, .9, 1.0], labels=["<50", "50–60", "60–70", "70–80", "80–90", "90+"]).astype(str)
    out = []
    for dim in ("lig", "aile", "taraf", "model_piyasa", "olasılık_dilimi"):
        for k, g in df.groupby(dim):
            n = len(g)
            gap = float((g["p"] - g["y"]).mean())
            se = float(np.sqrt((g["p"] * (1 - g["p"])).sum()) / n) if n else float("nan")
            z = gap / se if se > 0 else 0.0
            pval = float(math.erfc(abs(z) / math.sqrt(2)))
            out.append({"boyut": dim, "grup": str(k), "n": n, "ort_olasılık": round(float(g["p"].mean()), 3), "gerçekleşme": round(float(g["y"].mean()), 3),
                        "sapma": round(gap, 3), "p_değeri": round(pval, 4) if n >= min_n else None})
    tested = sorted([o for o in out if o["p_değeri"] is not None], key=lambda o: o["p_değeri"])
    m = len(tested)
    for i, o in enumerate(tested, 1):
        o["q"] = round(min(1.0, o["p_değeri"] * m / i), 4)
    for i in range(m - 2, -1, -1):  # BH monotonluk
        tested[i]["q"] = min(tested[i]["q"], tested[i + 1]["q"])
    for o in out:
        o["durum"] = ("az örnek (test edilmedi)" if o["p_değeri"] is None else
                      ("SİSTEMATİK: model fazla iyimser" if o["sapma"] > 0 else "SİSTEMATİK: model fazla temkinli") if o.get("q", 1) < fdr else "anlamlı sapma yok")
    return {"n": len(df), "gün": len(reports), "yöntem": "ortalama(olasılık − gerçekleşme), binom standart hata, Benjamini–Hochberg q<0,10; en az 30 tahmin",
            "uyarı": "Aynı maçın birçok seçeneği birbirinden bağımsız değildir; p-değerleri iyimserdir. Bulgular hipotezdir, model değişikliği değildir.",
            "gruplar": sorted(out, key=lambda o: (o["durum"].startswith("az"), o.get("q", 1)))}


def test_dirs(log_dir: str | None) -> list:
    """Elle sabitlenen günler (depoda) + otomatik sabitlenen günler (günlük dalında). Aynı gün ikisinde varsa depodaki kullanılır."""
    seen, out = set(), []
    for base in [TESTS] + ([os.path.join(log_dir, "daily_tests")] if log_dir else []):
        for d in sorted(glob.glob(os.path.join(base, "*", "snapshot.json"))):
            day = os.path.basename(os.path.dirname(d))
            if day not in seen:
                seen.add(day); out.append(os.path.dirname(d))
    return sorted(out, key=os.path.basename)


def evaluate_all(log_dir: str | None) -> list:
    reps, feed = [], rf.fetch_worker(br.LIVE_URL, days=30)
    for d in test_dirs(log_dir):
        # Sonuç kaynağına göre değerlendirme yalnızca son 30 gün için yenilenir; daha eski raporlar olduğu gibi kalır.
        if os.path.exists(os.path.join(d, "report.json")) and (datetime.now(timezone.utc).date() - datetime.fromisoformat(os.path.basename(d)).date()).days > 30:
            reps.append(json.load(open(os.path.join(d, "report.json"), encoding="utf-8")))
            continue
        reps.append(evaluate_day(d, feed))
    if log_dir:
        os.makedirs(os.path.join(log_dir, "bulletin"), exist_ok=True)
        slim = [{k: v for k, v in r.items() if k != "maçlar"} | {"maçlar": [e for e in r["maçlar"] if e["durum"] == "sonuçlandı"],
                "bekleyen_maç": sum(e["durum"] != "sonuçlandı" for e in r["maçlar"])} for r in reps]
        for x in slim:
            for k_ in ("seçim_kayıtları", "x12_kayıtları", "x12_piyasa_kayıtları", "skor_kayıtları"):
                x.pop(k_, None)
        json.dump(slim, open(os.path.join(log_dir, "bulletin", "daily_tests.json"), "w", encoding="utf-8"), ensure_ascii=False, default=str)
        json.dump(systematic_scan(reps), open(os.path.join(log_dir, "bulletin", "error_scan.json"), "w", encoding="utf-8"), ensure_ascii=False, default=str)
    return reps


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "freeze":
        cutoff = a[a.index("--cutoff") + 1] if "--cutoff" in a else datetime.now(timezone.utc).isoformat()
        print(freeze(a[1], cutoff, os.environ.get("LOG_DIR")))
    elif a and a[0] == "auto":
        # Otomatik akış (GitHub Actions): bugünün tahminlerini ilk çalıştırmada sabitle (günlük dalına), sonra bütün günleri değerlendir.
        log = a[1] if len(a) > 1 else os.environ.get("LOG_DIR")
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if not any(os.path.basename(d) == today for d in test_dirs(log)):
            try:
                print("sabitlendi", freeze(today, datetime.now(timezone.utc).isoformat(), log, os.path.join(log, "daily_tests")))
            except (Exception, SystemExit) as e:  # noqa: BLE001 — fikstürde o gün maç yoksa vb. (maçsız gün iş akışını durdurmamalı)
                print("sabitlenemedi:", e)
        for r in evaluate_all(log):
            print(r["gün"], r["sonuçlanan_maç"], "/", r["maç"], r["tahminler"])
    elif a and a[0] == "evaluate":
        for r in evaluate_all(a[1] if len(a) > 1 else os.environ.get("LOG_DIR")):
            print(r["gün"], r["sonuçlanan_maç"], "/", r["maç"], r["tahminler"])
    else:
        print(__doc__)
