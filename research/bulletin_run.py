"""Günün bülteni — otomatik üretim, kayıt ve değerlendirme (GitHub Actions'ta çalışır; kullanıcı girdisi yok).

1. Yaklaşan maçlar iki kaynaktan birleştirilir: football-data.co.uk fixtures.csv (oranları taşır; Last-Modified zamanı oran zamanıdır)
   ve football-data.org (Cloudflare işçisinin önbelleği; 8 lig, oran yok). Aynı maç iki kaynakta varsa co.uk satırı kullanılır,
   başlama saati farkı çelişki olarak raporlanır. fixtures.csv alınamazsa veya eskiyse fikstür football-data.org'dan gelir.
   Sezon dosyasında henüz olmayan son sonuçlar football-data.org'dan eklenir (yalnızca skor ve ilk yarı).
2. Geçmiş sonuç dosyası olan her lig için futbol_lab.bulletin ile analiz eder; kritik veri hatası olan lig engellenir.
3. LOG_DIR/bulletin/latest.json (site bunu okur) ve zaman damgalı kopyasını yazar.
4. Tekil seçenekleri, simülasyon kombinasyonlarını ve skor tahminlerini İLK üretildikleri hâliyle günlüğe ekler (sonradan değişmez).
5. Sonuçlanan maçları değerlendirir: LOG_DIR/bulletin/performance.json.
Kullanım: LOG_DIR=<klasör> [CACHE_DIR=data/raw] python research/bulletin_run.py
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import time
import sys
import urllib.request
from datetime import datetime, timezone

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE]

from futbol_lab import pipeline  # noqa: E402
from futbol_lab.bulletin import (COUPON_CATEGORIES, build_selections, coupons, league_matches, market_odds_from_fixtures,  # noqa: E402
                                 score_picks, settle)
from futbol_lab.forward_eval import pair_key  # noqa: E402
from futbol_lab.schema import normalize  # noqa: E402
from futbol_lab.sources import football_data as fd  # noqa: E402
from futbol_lab.sources import football_data_org as fo  # noqa: E402
from futbol_lab.sources import odds_api as oa  # noqa: E402

BASE = "https://www.football-data.co.uk/"
UA = {"User-Agent": "futbol-lab-bulletin (research, non-commercial)"}
HISTORY_SEASONS = 7
CURRENT_MAX_AGE_H = 6


# football-data.co.uk: sitenin koşulları otomatik bot/yapay zekâ kullanımını kapsam dışı tutuyor. Sahibinden izin alınana
# kadar otomatik indirme KAPALI; yalnızca daha önce indirilmiş önbellek dosyaları okunur. İzin alınırsa FDCO_DOWNLOAD=izinli.
FDCO_ALLOWED = os.environ.get("FDCO_DOWNLOAD", "") == "izinli"


class DownloadPaused(RuntimeError):
    pass


def get(url: str) -> tuple[str, dict]:
    if "football-data.co.uk" in url and not FDCO_ALLOWED:
        raise DownloadPaused("football-data.co.uk otomatik indirme izin alınana kadar durduruldu")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read().decode("utf-8", errors="replace"), dict(r.headers)


def history_texts(div: str, now: datetime, cache: str | None) -> list:
    last = now.year if now.month >= 7 else now.year - 1
    out = []
    for y in range(last - HISTORY_SEASONS + 1, last + 1):
        code = fd.season_code(y)
        path = os.path.join(cache, f"{div}_{code}.csv") if cache else None
        # Geçmiş sezonlar önbellekten; içinde bulunulan sezon en fazla CURRENT_MAX_AGE_H saatte bir indirilir.
        # (football-data.co.uk verisi bireysel kullanım için sunuluyor; sunucuya gereksiz yük bindirilmez.)
        if path and os.path.exists(path) and (y < last or not FDCO_ALLOWED or time.time() - os.path.getmtime(path) < CURRENT_MAX_AGE_H * 3600):
            out.append(open(path, encoding="utf-8", errors="replace").read())
            continue
        try:
            t, _ = get(f"{BASE}mmz4281/{code}/{div}.csv")
        except Exception:  # noqa: BLE001 — o sezon dosyası yoksa atla
            continue
        if path:
            os.makedirs(cache, exist_ok=True)
            open(path, "w", encoding="utf-8").write(t)
        out.append(t)
    return out


FX_HEADER = "Div,Date,Time,HomeTeam,AwayTeam\n"


def load_fixtures() -> dict:
    """İki kaynaklı fikstür girdisi. Bir kaynak alınamazsa diğeriyle devam edilir (hata raporlanır)."""
    out = {"fx_text": FX_HEADER, "fx_mod": None, "fd": [], "fd_alındı": None, "hatalar": []}
    cache = os.environ.get("CACHE_DIR", os.path.join(ROOT, "data", "raw"))
    cpath = os.path.join(cache, "fixtures.csv")
    try:
        if FDCO_ALLOWED or not os.path.exists(cpath):
            raise FileNotFoundError
        # Haftada en fazla iki kez indirilen önbellek kopyası (research/fdco_fetch.py); tarihi Last-Modified ile bildirilir.
        meta = json.load(open(os.path.join(cache, "fixtures.meta.json"))) if os.path.exists(os.path.join(cache, "fixtures.meta.json")) else {}
        out["fx_text"], out["fx_mod"] = open(cpath, encoding="utf-8").read().lstrip("\ufeff"), meta.get("Last-Modified")
    except FileNotFoundError:
        try:
            t, hdr = get(BASE + "fixtures.csv")
            out["fx_text"], out["fx_mod"] = t.lstrip("\ufeff"), hdr.get("Last-Modified")
        except Exception as e:  # noqa: BLE001
            out["hatalar"].append(f"football-data.co.uk fixtures.csv alınamadı: {e}")
    try:
        m = fo.get_json("/fd/matches")
        out["fd"], out["fd_alındı"] = m.get("maçlar", []), m.get("alındı")
    except Exception as e:  # noqa: BLE001
        out["hatalar"].append(f"football-data.org (işçi önbelleği) alınamadı: {e}")
    return out


def div_inputs(div: str, hist: list, fx: dict, start: pd.Timestamp, end: pd.Timestamp, season_fd: list | None = None) -> tuple[list, str, dict]:
    """Bir lig için model girdisi: geçmiş metinleri (+ football-data.org'dan eksik son sonuçlar) ve birleşik fikstür metni."""
    rep = {}
    base = fd.convert_auto(hist) if hist else None
    ref = sorted(set(base.home_team) | set(base.away_team)) if base is not None and len(base) else []
    sub = fd._filter_div(fx["fx_text"], div)
    sub_df = fo.read_csv_text(sub)
    existing = set(zip(sub_df.get("HomeTeam", []), sub_df.get("AwayTeam", [])))
    rows, r = fo.fixture_rows(div, ref, fx["fd"], start, end, existing)
    rep["fikstür_football-data.org"] = r
    # başlama saati çelişkisi (aynı maç iki kaynakta)
    if len(sub_df) and fx["fd"]:
        nm = fo.name_map(div, ref, fx["fd"])
        fdt = {(nm.get(m["ev"]), nm.get(m["deplasman"])): m["başlama"] for m in fx["fd"] if m.get("div") == div and m.get("durum") == "başlamadı"}
        conf = []
        for x in sub_df.itertuples():
            k = (x.HomeTeam, x.AwayTeam)
            if k in fdt:
                ut = uk_to_utc(pd.to_datetime(f"{x.Date} {x.Time}", dayfirst=True))
                if ut and abs((pd.Timestamp(ut) - pd.Timestamp(fdt[k])).total_seconds()) > 15 * 60:
                    conf.append({"maç": f"{k[0]} - {k[1]}", "fixtures.csv_utc": ut, "football-data.org_utc": fdt[k]})
        rep["başlama_saati_çelişkisi"] = conf
    if len(rows):
        sub = sub.rstrip("\n") + "\n" + fo.to_csv_text(list(sub_df.columns) or fo.CO_UK_COLS, rows).split("\n", 1)[1]
        if not len(sub_df):
            sub = fo.to_csv_text(fo.CO_UK_COLS, rows)
    extra = []
    if season_fd and base is not None and len(base):
        last = pd.to_datetime(base.loc[base.home_goals.notna(), "kickoff"], utc=True).max()
        rec = fo.recent_results(div, ref, season_fd, last)
        rep["sezon_dosyasında_olmayan_son_sonuç"] = int(len(rec))
        if len(rec):
            extra = [rec.to_csv(index=False)]
    return hist + extra, sub, rep


def _keys(df: pd.DataFrame, key: list) -> pd.Series:
    """Anahtar sütunlarından metin anahtar; boş değerler "" olur (pandas sürümünden bağımsız)."""
    return df[key].apply(lambda col: col.map(lambda v: "" if pd.isna(v) else str(v))).agg("|".join, axis=1)


def append_first(path: str, rows: pd.DataFrame, key: list) -> int:
    """Yalnızca daha önce kaydedilmemiş anahtarlar eklenir; mevcut satırlar asla değişmez."""
    if not len(rows):
        return 0
    old = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame(columns=rows.columns)
    for k in key:  # eski kayıt biçiminde olmayan anahtar sütunu boş sayılır (eski satırlar değişmez)
        if k not in old.columns:
            old[k] = np.nan
    if len(old):
        k_old = set(_keys(old, key))
        rows = rows[~_keys(rows, key).isin(k_old)]
    if len(rows):
        pd.concat([old, rows], ignore_index=True).to_csv(path, index=False)
    return int(len(rows))


def periods(ts: pd.Series, now: pd.Timestamp) -> dict:
    t = pd.to_datetime(ts, utc=True)
    return {"son_gün": t >= now - pd.Timedelta(days=1), "son_hafta": t >= now - pd.Timedelta(days=7),
            "son_ay": t >= now - pd.Timedelta(days=30), "tüm_zamanlar": pd.Series(True, index=ts.index)}


def binary_summary(p: np.ndarray, y: np.ndarray) -> dict:
    if not len(y):
        return {"n": 0}
    pc = np.clip(p, 1e-6, 1 - 1e-6)
    return {"n": int(len(y)), "isabet": round(float(y.mean()), 4), "ort_olasılık": round(float(p.mean()), 4),
            "brier": round(float(((p - y) ** 2).mean()), 4), "log_loss": round(float((-(y * np.log(pc) + (1 - y) * np.log(1 - pc))).mean()), 4)}


def evaluate(log_dir: str, results: pd.DataFrame, now: pd.Timestamp) -> dict:
    res = results.assign(_k=pair_key(results)).drop_duplicates("_k").set_index("_k")
    out = {"güncellendi": now.isoformat(timespec="seconds"),
           "not": "Yalnızca sonucu kaynakta yayımlanmış maçlar değerlendirilir. Tahminler ilk üretildikleri hâliyle kayıtlıdır; başarısızlar silinmez."}
    sp = os.path.join(log_dir, "bulletin_selections.csv")
    if os.path.exists(sp):
        S = pd.read_csv(sp)
        S["_k"] = pair_key(S)
        S["y"] = [settle(sel, res.loc[k].to_dict()) if k in res.index else None for sel, k in zip(S["seçenek"], S["_k"])]
        done = S[S["y"].notna()].copy()
        done["y"] = done["y"].astype(int)
        per = periods(done["başlama"], now)
        out["tekil"] = {name: binary_summary(done.loc[m, "olasılık"].to_numpy(float), done.loc[m, "y"].to_numpy()) for name, m in per.items()}
        out["tekil_tür"] = {t: binary_summary(g["olasılık"].to_numpy(float), g["y"].to_numpy()) for t, g in done.groupby("tür")}
        out["tekil_lig"] = {t: binary_summary(g["olasılık"].to_numpy(float), g["y"].to_numpy()) for t, g in done.groupby("lig")}
        main = done["ana_liste"].fillna(False).astype(bool) if "ana_liste" in done else done["piyasa_oranı"].fillna(0) >= 1.30
        dm = done[main]
        if len(dm):
            pm = periods(dm["başlama"], now)
            out["ana_liste"] = {name: binary_summary(dm.loc[m, "olasılık"].to_numpy(float), dm.loc[m, "y"].to_numpy()) for name, m in pm.items()}
        ob = [1.30, 1.50, 1.80, 2.20, 3.00, 5.00, 1000]
        wo = done[done["piyasa_oranı"].notna()]
        out["oran_aralığı"] = []
        for lo, hi in zip(ob[:-1], ob[1:]):
            g = wo[(wo["piyasa_oranı"] >= lo) & (wo["piyasa_oranı"] < hi)]
            out["oran_aralığı"].append({"aralık": f"{lo:.2f}–{hi:.2f}" if hi < 1000 else f"{lo:.2f}+", "n": int(len(g)),
                                        "ort_olasılık": round(float(g["olasılık"].mean()), 3) if len(g) else None,
                                        "piyasa_ort_olasılık": round(float(g["piyasa_olasılığı"].mean()), 3) if len(g) else None,
                                        "gerçekleşme": round(float(g["y"].mean()), 3) if len(g) else None,
                                        "parasız_birim_sonuç": round(float((g["y"] * g["piyasa_oranı"]).sum() - len(g)), 2) if len(g) else None})
        # Başarısız tahminlerin kural tabanlı sınıflandırması (her hatanın açıklanabilir olduğu varsayılmaz: "doğal belirsizlik" ayrı sınıftır).
        fail = done[done["y"] == 0].copy()
        def cls(r):
            if str(r.get("veri_yeterliliği")) in ("düşük", "orta"):
                return "veri yetersizliği"
            if pd.notna(r.get("piyasa_olasılığı")) and abs(r["olasılık"] - r["piyasa_olasılığı"]) > 0.07:
                return "model–piyasa ayrışması (model yanlılığı adayı)"
            if r["olasılık"] >= 0.75:
                return "yüksek güvenle yanılma (olağandışı sonuç adayı)"
            return "doğal belirsizlik (olasılık zaten sınırlıydı)"
        if len(fail):
            fail["sınıf"] = fail.apply(cls, axis=1)
            out["hata_sınıfları"] = {k: int(v) for k, v in fail["sınıf"].value_counts().items()}
            out["hata_sınıfları_not"] = ("Kural tabanlı ön sınıflandırma; nedensellik iddiası değildir. Belirli bir sınıf belirgin biçimde büyürse "
                                         "Araştırma Merkezi'nde hipotez olarak ele alınır ve yalnızca bağımsız testte doğrulanırsa modele yansır.")
        bins = [0.0, 0.3, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0001]
        out["kalibrasyon"] = []
        for lo, hi in zip(bins[:-1], bins[1:]):
            g = done[(done["olasılık"] >= lo) & (done["olasılık"] < hi)]
            if not len(g):
                continue
            out["kalibrasyon"].append({"dilim": f"%{int(lo * 100)}–{min(int(hi * 100), 100)}", "n": int(len(g)),
                                       "ort_olasılık": round(float(g["olasılık"].mean()), 3) if len(g) else None,
                                       "gerçekleşme": round(float(g["y"].mean()), 3) if len(g) else None})
        out["bekleyen_tekil"] = int(S["y"].isna().sum())
        out["son_sonuçlananlar"] = done.sort_values("başlama").tail(40)[["başlama", "lig", "ev", "deplasman", "seçenek", "olasılık", "y"]].to_dict("records")
    cp = os.path.join(log_dir, "bulletin_coupons.csv")
    if os.path.exists(cp):
        C = pd.read_csv(cp)
        rows = []
        for r in C.itertuples():
            legs = json.loads(r.ayaklar)
            ys = []
            for l_ in legs:
                k = f"{l_['sezon']}|{l_['ev']}|{l_['deplasman']}"
                ys.append(settle(l_["seçenek"], res.loc[k].to_dict()) if k in res.index else None)
            if any(v == 0 for v in ys):
                y = 0
            elif all(v == 1 for v in ys):
                y = 1
            else:
                y = None
            rows.append({"tarih": r.tarih, "hedef": r.hedef_oran, "oran": r.toplam_oran, "p": r.birleşik_olasılık, "y": y,
                         "tutan_ayak": int(sum(v == 1 for v in ys)), "ayak": len(ys)})
        R = pd.DataFrame(rows)
        dn = R[R["y"].notna()] if len(R) else R
        cat_name = {c["hedef"]: c["ad"] for c in COUPON_CATEGORIES}
        out["kombinasyon"] = {cat_name.get(h, f"{h:g}"): {**binary_summary(g["p"].to_numpy(float), g["y"].astype(int).to_numpy()),
                                             "ort_toplam_oran": round(float(g["oran"].mean()), 2) if len(g) else None,
                                             "parasız_simülasyon_birim_getiri": round(float((g["y"].astype(int) * g["oran"]).sum() - len(g)), 2) if len(g) else None}
                              for h, g in dn.groupby("hedef")} if len(dn) else {}
        out["kombinasyon_kayıtları"] = R.tail(30).to_dict("records") if len(R) else []
    scp = os.path.join(log_dir, "bulletin_scores.csv")
    if os.path.exists(scp):
        Z = pd.read_csv(scp)
        Z["anahtar"] = pair_key(Z)
        rr = []
        for r in Z.itertuples():
            if r.anahtar not in res.index:
                continue
            x = res.loc[r.anahtar]
            if pd.isna(x["home_goals"]):
                continue
            real = f"{int(x['home_goals'])}-{int(x['away_goals'])}"
            top = json.loads(r.maç_sonu_ilk3)
            real_ht = f"{int(x['ht_home_goals'])}-{int(x['ht_away_goals'])}" if pd.notna(x.get("ht_home_goals")) else None
            top_ht = json.loads(r.ilk_yarı_ilk3)
            rr.append({"başlama": r.başlama, "maç": f"{r.ev} – {r.deplasman}", "gerçek": real, "tahmin1": top[0]["skor"], "p1": top[0]["olasılık"],
                       "ilk1": int(real == top[0]["skor"]), "ilk3": int(real in [t["skor"] for t in top]), "p_ilk3": sum(t["olasılık"] for t in top),
                       "iy_ilk1": None if real_ht is None else int(real_ht == top_ht[0]["skor"]),
                       "iy_ilk3": None if real_ht is None else int(real_ht in [t["skor"] for t in top_ht])})
        R = pd.DataFrame(rr)
        out["skor"] = {"n": int(len(R))}
        if len(R):
            out["skor"].update({"birinci_skor_isabeti": round(float(R["ilk1"].mean()), 3), "birinci_skor_ort_olasılık": round(float(R["p1"].mean()), 3),
                                "ilk_üç_kapsama": round(float(R["ilk3"].mean()), 3), "ilk_üç_ort_olasılık": round(float(R["p_ilk3"].mean()), 3),
                                "ilk_yarı_birinci_isabet": round(float(R["iy_ilk1"].dropna().mean()), 3) if R["iy_ilk1"].notna().any() else None,
                                "ilk_yarı_ilk_üç_kapsama": round(float(R["iy_ilk3"].dropna().mean()), 3) if R["iy_ilk3"].notna().any() else None,
                                "kayıtlar": R.tail(30).to_dict("records")})
    out["canlı"] = live_eval(log_dir, now)
    return out


LIVE_URL = os.environ.get("LIVE_URL", "https://futbol-lab-canli.burhan-r-unlu.workers.dev/")


def live_eval(log_dir: str, now, fetched: dict | None = None) -> dict:
    """Canlı işçinin kontrol dakikası kayıtlarını kalıcı günlüğe ekler (ilk kayıt korunur, silinmez) ve sonuçlananları puanlar."""
    lp, rp = os.path.join(log_dir, "live_predictions.csv"), os.path.join(log_dir, "live_results.json")
    if fetched is None:
        try:
            with urllib.request.urlopen(urllib.request.Request(LIVE_URL + "log?days=30", headers={"User-Agent": "futbol-lab-bulletin/1.0"}), timeout=60) as r:  # Cloudflare varsayılan Python kimliğini reddeder
                fetched = json.loads(r.read().decode())
        except Exception as e:  # işçiye ulaşılamazsa mevcut kayıtlar yine değerlendirilir
            fetched, err = {}, str(e)
        else:
            err = None
    else:
        err = None
    results = json.load(open(rp)) if os.path.exists(rp) else {}
    rows = []
    for d, v in fetched.items():
        results.update({str(k): x for k, x in (v.get("sonuçlar") or {}).items()})
        for key, x in (v.get("kayıtlar") or {}).items():
            rows.append({"anahtar": key, "gün": d, "id": str(x["id"]), "kontrol": x["kontrol"], "dakika": x["dakika"], "lig": x["lig"], "ev": x["ev"], "deplasman": x["deplasman"],
                         "skor": f"{x['skor'][0]}-{x['skor'][1]}", "kırmızı": f"{x['kırmızı'][0]}-{x['kırmızı'][1]}", "p_ev": x["p"][0], "p_x": x["p"][1], "p_dep": x["p"][2],
                         "skor_ilk3": json.dumps([t["skor"] for t in x["skor_ilk3"]]), "bültenle_eşleşti": int(bool(x["eşleşti"])), "kaydedildi": x["kaydedildi"]})
    if rows:
        append_first(lp, pd.DataFrame(rows), ["anahtar"])
    with open(rp, "w") as f:
        json.dump(results, f)
    out = {"kaynak": "Cloudflare işçisi + API-Football ücretsiz paket", "işçiye_erişim_hatası": err}
    if not os.path.exists(lp):
        out.update({"durum": "kayıt yok", "not": "Henüz kaydedilmiş canlı tahmin yok (canlı veri anahtarı tanımlandıktan sonra maç saatlerinde birikir)."})
        return out
    L = pd.read_csv(lp, dtype={"id": str})
    L["sonuç"] = L["id"].map(lambda i: results.get(i))
    done = L[L["sonuç"].notna()].copy()
    out["bekleyen"] = int(L["sonuç"].isna().sum())
    if not len(done):
        out.update({"durum": "sonuçlanan yok", "not": f"{len(L)} canlı tahmin kaydedildi; sonuçları henüz alınmadı."})
        return out
    gh = done["sonuç"].map(lambda x: x[0]); ga = done["sonuç"].map(lambda x: x[1])
    y = np.where(gh > ga, 0, np.where(gh == ga, 1, 2))
    P = done[["p_ev", "p_x", "p_dep"]].to_numpy(float)
    Y = np.eye(3)[y]
    cP, cY = P.cumsum(1)[:, :2], Y.cumsum(1)[:, :2]
    done["rps"] = ((cP - cY) ** 2).sum(1) / 2
    done["brier"] = ((P - Y) ** 2).sum(1)
    done["ll"] = -np.log(np.clip(P[np.arange(len(y)), y], 1e-12, 1))
    done["isabet"] = (P.argmax(1) == y).astype(int)
    done["skor_ilk3_kapsama"] = [int(f"{a}-{b}" in json.loads(s)) for a, b, s in zip(gh, ga, done["skor_ilk3"])]
    agg = lambda g: {"n": int(len(g)), "isabet": round(float(g["isabet"].mean()), 3), "RPS": round(float(g["rps"].mean()), 4),
                     "Brier": round(float(g["brier"].mean()), 4), "log_loss": round(float(g["ll"].mean()), 4), "skor_ilk3_kapsama": round(float(g["skor_ilk3_kapsama"].mean()), 3)}
    out.update({"durum": "tamam", "tüm": agg(done), "kontrol_dakikası": {f"{int(k)}. dk": agg(g) for k, g in done.groupby("kontrol")},
                "bültenle_eşleşen": agg(done[done["bültenle_eşleşti"] == 1]) if (done["bültenle_eşleşti"] == 1).any() else None,
                "not": "Canlı tahminler 1X2 olasılıklarıyla RPS/Brier/log-loss üzerinden değerlendirilir; her maç birden çok kontrol dakikasında yer alır (bağımsız değildir)."})
    return out


def match_details(matches: list, sels: list) -> list:
    """Ayrıntılı maç analizi: oranı olmayan istatistiksel tahminler YALNIZCA burada gösterilir."""
    by = {}
    for s_ in sels:
        by.setdefault(s_["match_id"], []).append({k: s_[k] for k in ("seçenek", "tür", "olasılık", "piyasa_oranı", "belirsizlik_düzeyi", "ana_liste")})
    out = []
    for m in matches:
        if "olasılıklar" not in m:
            out.append({k: m.get(k) for k in ("match_id", "lig", "başlama", "başlama_utc", "ev", "deplasman", "veri_yeterliliği")} | {"durum": "yetersiz veri"})
            continue
        st = m["istatistikler"]
        out.append({**{k: m.get(k) for k in ("match_id", "lig", "başlama", "başlama_utc", "ev", "deplasman", "veri_yeterliliği", "lig_sürümü", "lig_sürüm_durumu")},
                    "durum": "tamam", "seçenekler": sorted(by.get(m["match_id"], []), key=lambda x: -x["olasılık"]),
                    "skor": m.get("skor"), "temel": {k: st.get(k) for k in ("elo_ev", "elo_dep", "λ_ev", "λ_dep", "kalibre_toplam_λ", "son5_puan_ev", "son5_puan_dep",
                                                                       "son10_attığı_ev", "son10_yediği_ev", "son10_attığı_dep", "son10_yediği_dep")}})
    return out


def load_validation() -> dict:
    validation = json.load(open(os.environ.get("VALIDATION", os.path.join(HERE, "results", "selection_validation.json")), encoding="utf-8"))
    # Ön kayıtlı onay testinde doğrulanan toplam gol türleri (v5g) bültene alınır; diğerleri doğrulanmamış kalır.
    conf_path = os.path.join(HERE, "results", "goal_calibration_confirm.json")
    if os.path.exists(conf_path):
        conf = json.load(open(conf_path, encoding="utf-8"))
        validation["v5g_w"] = conf["w"]
        for sel, v in conf["türler"].items():
            sides = [sel, sel.replace("Üst", "Alt")] if sel[0].isdigit() else ([sel, "KG Yok"] if sel == "KG Var" else [sel])
            for sd in sides:
                validation["türler"][sd] = {"durum": v["durum"], "kaynak": "ön kayıtlı onay testi (15 lig, 2025/26)", "ECE": v["ECE"]}
    return validation


def uk_to_utc(t) -> str | None:
    """Kaynak saatleri Birleşik Krallık yerel saatidir; yaz saatinde UTC+1."""
    try:
        return pd.Timestamp(t).tz_localize("Europe/London", ambiguous=True, nonexistent="shift_forward").tz_convert("UTC").isoformat()
    except Exception:  # noqa: BLE001
        return None


def todays_coupons(log_dir: str, now) -> dict:
    """Bugün kaydedilmiş kuponlar (yeni biçim: tam kupon JSON'u). Kayıt değişmez; bülten bunları aynen gösterir."""
    p = os.path.join(log_dir, "bulletin_coupons.csv")
    if not os.path.exists(p):
        return {}
    C = pd.read_csv(p)
    if "kupon" not in C.columns:
        return {}
    C = C[(C["tarih"] == now.strftime("%Y-%m-%d")) & C["kupon"].notna()]
    return {json.loads(k)["kategori"]: json.loads(k) for k in C["kupon"]}


def main():
    log_dir = os.environ.get("LOG_DIR", os.path.join(ROOT, "log"))
    cache = os.environ.get("CACHE_DIR", os.path.join(ROOT, "data", "raw"))
    now = datetime.now(timezone.utc)
    nts = pd.Timestamp(now)
    stamp = now.isoformat(timespec="seconds")
    validation = load_validation()
    fxs = load_fixtures()
    fx_text, fx_mod = fxs["fx_text"], fxs["fx_mod"]
    fx = pd.read_csv(io.StringIO(fx_text))
    horizon = (nts - pd.Timedelta(hours=3), nts + pd.Timedelta(days=7))
    fd_divs = {m["div"] for m in fxs["fd"] if m.get("div") in fo.COMP_OF and m.get("durum") == "başlamadı"
               and horizon[0] <= pd.Timestamp(m["başlama"]) <= horizon[1]}
    try:
        odds_api = oa.fetch()
    except Exception as e:  # noqa: BLE001
        odds_api, fxs["hatalar"] = None, fxs["hatalar"] + [f"The Odds API (işçi önbelleği) alınamadı: {e}"]
    odds_divs = {lg.get("div") for lg in (odds_api or {}).get("ligler", {}).values()
                 if any(horizon[0] <= pd.Timestamp(m["başlama"]) <= horizon[1] for m in lg.get("maçlar", []))}
    divs = sorted(set(fx["Div"].dropna()) | fd_divs | {d for d in odds_divs if d})
    kaynak_rapor = {}
    try:
        fd_tables = fo.get_json("/fd/standings").get("tablolar", {})
    except Exception:  # noqa: BLE001
        fd_tables = {}
    if os.environ.get("BULLETIN_DIVS"):
        divs = [d for d in divs if d in os.environ["BULLETIN_DIVS"].split(",")]
    matches, leagues, results = [], {}, []
    ids_by_key = {}
    api_rows = []
    for div in divs:
        name = fd.LEAGUE_NAMES.get(div)
        if name is None:
            leagues[div] = {"durum": "atlandı", "neden": "Lig tanımı yok"}
            continue
        try:
            hist = history_texts(div, now, cache)
            if not hist:
                leagues[name] = {"durum": "atlandı", "neden": "Geçmiş sonuç dosyası alınamadı"}
                continue
            season_fd = None
            if div in fo.COMP_OF:
                try:
                    season_fd = fo.get_json(f"/fd/season?comp={fo.COMP_OF[div]}").get("maçlar")
                except Exception:  # noqa: BLE001
                    season_fd = None
            hist, sub, kaynak_rapor[name] = div_inputs(div, hist, fxs, horizon[0], horizon[1], season_fd)
            if odds_api:  # The Odds API'de olup fikstürde olmayan maçlar fikstüre eklenir (başlama saati kaynaktan)
                sub, kaynak_rapor[name]["fikstür_the_odds_api"] = oa.add_fixtures(sub, odds_api, div, hist, horizon[0], horizon[1])
            df = fd.convert_auto(hist + [sub])
            c = pipeline.check(df, as_of=nts)
            played = normalize(df)
            results.append(played[played["home_goals"].notna()])
            if div in fo.COMP_OF and fo.COMP_OF[div] in fd_tables:
                cur = played[played["home_goals"].notna() & (played["season"] == played["season"].max())]
                kaynak_rapor[name]["puan_durumu_karşılaştırması"] = fo.standings_check(div, cur, fd_tables[fo.COMP_OF[div]])
            if not c["gate"].allowed:
                leagues[name] = {"durum": "engellendi", "neden": " | ".join(c["gate"].reasons)}
                continue
            if odds_api:
                r_, kaynak_rapor[name]["oran_the_odds_api"] = oa.rows_for_div(odds_api, div, sorted(set(played.home_team) | set(played.away_team)))
                api_rows.append(r_)
            ms = league_matches(df, nts, validation)
            up = played[played["home_goals"].isna()]
            for r in up.itertuples():
                ids_by_key[(div, r.home_team, r.away_team)] = r.match_id
            matches += ms
            leagues[name] = {"durum": "tamam", "maç": len(ms), "yetersiz_veri": sum(1 for m in ms if "olasılıklar" not in m)}
            print(div, len(ms), flush=True)
        except Exception as e:  # noqa: BLE001 — bir lig hatası diğerlerini durdurmaz
            leagues[name] = {"durum": "hata", "neden": str(e)[:200]}
            print("HATA", div, e, flush=True)
    odds_time = pd.Timestamp(fx_mod).tz_convert("UTC").isoformat() if fx_mod else None
    for m in matches:
        m["başlama_utc"] = uk_to_utc(m["başlama"])
    api_df = pd.concat(api_rows, ignore_index=True) if api_rows else None
    odds = market_odds_from_fixtures(oa.merge(fx, api_df), ids_by_key, odds_time)
    sels, hidden = build_selections(matches, validation, odds, stamp)
    prev_perf = {}
    try:
        prev_perf = json.load(open(os.path.join(log_dir, "bulletin", "performance.json"), encoding="utf-8")).get("kombinasyon", {})
    except Exception:  # noqa: BLE001
        pass
    cps = coupons(sels, history=prev_perf, fixed=todays_coupons(log_dir, now))
    scores = score_picks(matches)
    data_sha = hashlib.sha256((fx_text + json.dumps(sorted((m.get("id"), m.get("başlama")) for m in fxs["fd"]), default=str)).encode()).hexdigest()[:16]
    extra = None
    try:
        nl, _ = get(BASE + "new_league_fixtures.csv")
        ndf = pd.read_csv(io.StringIO(nl.lstrip("﻿")))
        extra = {"maç": int(len(ndf)), "ülkeler": sorted(ndf["Country"].dropna().unique().tolist()),
                 "durum": "değerlendirilmedi", "neden": "Bu liglerin geçmiş dosyalarında ilk yarı, şut, korner ve kart verisi yok; modeller bu liglerde doğrulanmadı."}
    except Exception:  # noqa: BLE001
        pass
    cups = None
    try:
        cl = fo.get_json("/fd/season?comp=CL")
        ms_ = sorted(cl.get("maçlar", []), key=lambda m: m.get("başlama") or "")
        up_ = [m for m in ms_ if m.get("durum") == "başlamadı" and nts <= pd.Timestamp(m["başlama"]) <= nts + pd.Timedelta(days=14)]
        last_ = [m for m in ms_ if m.get("durum") == "bitti"][-8:]
        cups = {"Şampiyonlar Ligi": {"kaynak": "football-data.org", "alındı": cl.get("alındı"),
                "yaklaşan": [{k: m.get(k) for k in ("başlama", "aşama", "ev", "deplasman")} for m in up_],
                "son_sonuçlar": [{k: m.get(k) for k in ("başlama", "aşama", "ev", "deplasman", "ms", "iy")} for m in last_],
                "tahmin": "üretilmiyor",
                "neden": "Ligler arası takım gücünü ölçen doğrulanmış bir model yok; kupa maçları için olasılık uydurulmaz. Maçlar yalnızca fikstür/sonuç olarak gösterilir ve araştırma verisi olarak biriktirilir."}}
    except Exception:  # noqa: BLE001
        pass
    bulletin = {"üretildi": stamp, "avrupa_kupaları": cups, "kod": os.environ.get("GITHUB_SHA", "yerel")[:12], "veri_özeti": data_sha,
                "kaynak": {"fikstür_ve_oranlar": "football-data.co.uk/fixtures.csv", "fikstür_dosyası_güncelleme": fx_mod,
                           "ek_fikstür_ve_sonuç": "football-data.org v4 ücretsiz paket (Cloudflare işçisi önbelleği; oran içermez)",
                           "football-data.org_alındı": fxs["fd_alındı"], "kaynak_hataları": fxs["hatalar"], "lig_kaynak_raporu": kaynak_rapor,
                           "oran_zamanı": odds_time,
                           "ek_oran_kaynağı": {"kaynak": oa.SOURCE, "güncellendi": (odds_api or {}).get("güncellendi"),
                                               "bütçe": (odds_api or {}).get("bütçe"), "maç": int(len(api_df)) if api_df is not None else 0},
                           "oran_notu": "Oranlar dosyanın güncellendiği andaki piyasa ortalamasıdır (canlı değildir); başlama saatine kadar değişebilir.",
                           "saat_notu": "Başlama saatleri kaynakta Birleşik Krallık saatiyle verilir."},
                "ligler": leagues, "ek_ligler": extra, "maç_sayısı": len(matches),
                "maçlar": [{**{k: m.get(k) for k in ("match_id", "lig", "başlama", "başlama_utc", "ev", "deplasman", "veri_yeterliliği", "lig_sürümü", "lig_sürüm_durumu")},
                    "λ": [m["istatistikler"]["λ_ev"], m["istatistikler"]["λ_dep"]] if "istatistikler" in m else None,
                    "maç_öncesi_1x2": [round(m["olasılıklar"][k], 4) for k in ("MS 1", "MS X", "MS 2")] if "olasılıklar" in m else None,
                    "gölge": m.get("gölge")} for m in matches],
                "seçenekler": sels, "gösterilmeyen_türler": hidden, "kombinasyonlar": cps, "skor_tahminleri": scores,
                "canlı": {"durum": "işçi", "adres": LIVE_URL,
                          "açıklama": "Canlı veriler Cloudflare Workers üzerindeki işçiden gelir; kaynak durumu Canlı Analiz ekranında yazar."},
                "maç_analizleri": match_details(matches, sels)}
    bdir = os.path.join(log_dir, "bulletin")
    os.makedirs(bdir, exist_ok=True)
    js = json.dumps(bulletin, ensure_ascii=False, default=str)
    open(os.path.join(bdir, "latest.json"), "w", encoding="utf-8").write(js)
    # Günün ilk bülteni sıkıştırılmış arşiv kopyası olarak saklanır (depo büyümesini sınırlamak için günde bir).
    arch = os.path.join(bdir, "arşiv", f"{now.strftime('%Y-%m-%d')}.json.gz")
    if not os.path.exists(arch):
        import gzip
        os.makedirs(os.path.dirname(arch), exist_ok=True)
        with gzip.open(arch, "wt", encoding="utf-8") as fh:
            fh.write(js)
    season_of = {m["match_id"]: m.get("sezon") for m in matches}
    if sels:
        S = pd.DataFrame(sels)
        # yalnız başlamamış maçlar; değerlendirme %50 ve üzeri olasılıklı seçeneklerde yapılır (kalibrasyon dilimleri)
        S = S[(pd.to_datetime(S["başlama_utc"], utc=True) > nts) & ((S["olasılık"] >= 0.5) | S["ana_liste"])]
        S = S.assign(season=S["match_id"].map(season_of), home_team=S["ev"], away_team=S["deplasman"], kaydedildi=stamp, veri_özeti=data_sha,
                     kod=bulletin["kod"])[["kaydedildi", "match_id", "season", "lig", "başlama", "ev", "deplasman", "home_team", "away_team", "seçenek", "tür",
                                           "olasılık", "piyasa_oranı", "piyasa_olasılığı", "oran_zamanı", "ana_liste", "belirsizlik", "veri_yeterliliği", "model", "lig_sürüm_durumu", "veri_özeti", "kod"]]
        print("yeni tekil", append_first(os.path.join(log_dir, "bulletin_selections.csv"), S, ["match_id", "seçenek"]))
    cp_rows = []
    for c_ in cps:
        if c_["durum"] != "üretildi":
            continue
        legs = [{**l_, "sezon": season_of.get(l_["match_id"])} for l_ in c_["ayaklar"]]
        if min(pd.to_datetime(l_.get("başlama_utc") or l_["başlama"], utc=True) for l_ in legs) <= nts:
            continue
        if c_.get("sabit"):
            continue
        rec = {k: v for k, v in c_.items() if k not in ("geçmiş", "sabit")}
        rec["kaydedildi"] = stamp
        cp_rows.append({"tarih": now.strftime("%Y-%m-%d"), "kaydedildi": stamp, "kategori": c_["kategori"], "hedef_oran": c_["hedef_oran"], "toplam_oran": c_["toplam_oran"],
                        "birleşik_olasılık": c_["birleşik_olasılık"], "ayaklar": json.dumps(legs, ensure_ascii=False), "kupon": json.dumps(rec, ensure_ascii=False, default=str)})
    print("yeni kombinasyon", append_first(os.path.join(log_dir, "bulletin_coupons.csv"), pd.DataFrame(cp_rows), ["tarih", "kategori"]))
    if scores:
        Z = pd.DataFrame([{"kaydedildi": stamp, "match_id": s["match_id"], "season": season_of.get(s["match_id"]), "home_team": s["ev"], "away_team": s["deplasman"],
                           "ev": s["ev"], "deplasman": s["deplasman"], "başlama": s["başlama"], "model": s["model"],
                           "maç_sonu_ilk3": json.dumps(s["maç_sonu_ilk3"]), "ilk_yarı_ilk3": json.dumps(s["ilk_yarı_ilk3"])} for s in scores])
        Z = Z[pd.to_datetime(Z["başlama"].map(uk_to_utc), utc=True) > nts]
        print("yeni skor", append_first(os.path.join(log_dir, "bulletin_scores.csv"), Z, ["match_id"]))
    allres = pd.concat(results, ignore_index=True) if results else pd.DataFrame(columns=["season", "home_team", "away_team"])
    perf = evaluate(log_dir, allres, nts)
    json.dump(perf, open(os.path.join(bdir, "performance.json"), "w", encoding="utf-8"), ensure_ascii=False, default=str)
    print(json.dumps({"seçenek": len(sels), "kombinasyon": [c_.get("toplam_oran") for c_ in cps], "skor": len(scores), "ligler": leagues}, ensure_ascii=False)[:1500])


if __name__ == "__main__":
    main()
