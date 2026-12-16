"""Kapanış oranı karşılaştırması (CLV, H29) — parasız araştırma.

İki iş:
  archive <log_dir> : işçinin /odds/history?days=3 anlık görüntülerini log/odds_history/<gün>.json dosyalarına ekler
                      (yalnızca ekleme; aynı lig+tür+alınma zamanı ikinci kez yazılmaz).
  eval <log_dir>    : bulletin_selections.csv'deki ilk kaydedilmiş oranı (oran_zamanı bilinen satırlar) aynı maçın
                      başlamadan önceki SON anlık görüntüsüyle karşılaştırır → log/bulletin/clv.json.

Ölçüler (marjı çıkarılmış piyasa olasılığı p ile):
  hareket = p_kapanış − p_ilk  (pozitif: piyasa sonradan seçeneğe doğru kaydı)
  beceri  = model−p_ilk farkının yönü ile hareketin yönü aynı mı; eğim = cov(hareket, fark)/var(fark).
Kapanış görüntüsü ilk orandan sonra alınmamışsa satır değerlendirilmez (hareket tanımsız). Oran uydurulmaz.
"""
import glob
import json
import math
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from futbol_lab.results_feed import team_map  # noqa: E402
from futbol_lab.sources import football_data_org as fo  # noqa: E402

KEYS = {"MS 1": ("1x2", 0), "MS X": ("1x2", 1), "MS 2": ("1x2", 2), "2,5 Üst": ("ou", 0), "2,5 Alt": ("ou", 1)}


def archive(log_dir: str, hist: dict | None = None) -> int:
    hist = hist if hist is not None else fo.get_json("/odds/history?days=3")
    out_dir = os.path.join(log_dir, "odds_history")
    os.makedirs(out_dir, exist_ok=True)
    added = 0
    for day, snaps in sorted((hist or {}).get("günler", {}).items()):
        p = os.path.join(out_dir, f"{day}.json")
        cur = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []
        seen = {(s["sport"], s["tür"], s["alındı"]) for s in cur}
        new = [s for s in snaps or [] if (s["sport"], s["tür"], s["alındı"]) not in seen]
        if new:
            json.dump(cur + new, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
            added += len(new)
    return added


def fair(m: dict, kind: str):
    o = [m.get("AvgH"), m.get("AvgD"), m.get("AvgA")] if kind == "1x2" else [m.get("Avg>2.5"), m.get("Avg<2.5")]
    if any(x is None or not isinstance(x, (int, float)) or x <= 1 for x in o):
        return None
    inv = [1 / x for x in o]
    s = sum(inv)
    return [v / s for v in inv]


def _snapshots(log_dir: str) -> list:
    snaps = []
    for p in sorted(glob.glob(os.path.join(log_dir, "odds_history", "*.json"))):
        snaps += json.load(open(p, encoding="utf-8"))
    return snaps


def evaluate(log_dir: str) -> dict:
    sel_p = os.path.join(log_dir, "bulletin_selections.csv")
    sel = pd.read_csv(sel_p) if os.path.exists(sel_p) else pd.DataFrame()
    snaps = _snapshots(log_dir)
    rows = []
    if len(sel) and snaps:
        sel = sel[sel["seçenek"].isin(KEYS) & sel["oran_zamanı"].notna()].copy()
        sel["div"] = sel["match_id"].str.split("-").str[0]
        sel["start"] = pd.to_datetime(sel["başlama"], utc=True, errors="coerce")
        for div, g in sel.groupby("div"):
            cand = [(s, m) for s in snaps if s.get("div") == div for m in s.get("maçlar", [])]
            if not cand:
                continue
            ref = sorted(set(g.home_team) | set(g.away_team))
            nm = team_map(ref, sorted({m[k] for _, m in cand for k in ("ev", "deplasman")}))
            for _, r in g.iterrows():
                t0 = pd.Timestamp(r["oran_zamanı"])
                ms = [(pd.Timestamp(s["alındı"]), m) for s, m in cand
                      if nm.get(m["ev"]) == r.home_team and nm.get(m["deplasman"]) == r.away_team
                      and pd.Timestamp(s["alındı"]) < pd.Timestamp(m["başlama"])
                      and abs((pd.Timestamp(m["başlama"]) - r.start).total_seconds()) < 36 * 3600]
                if not ms:
                    continue
                tc, mc = max(ms, key=lambda x: x[0])
                if tc <= t0:
                    continue
                kind, i = KEYS[r["seçenek"]]
                pc = fair(mc, kind)
                p0 = r.get("piyasa_olasılığı")
                if pc is None or pd.isna(p0) or pd.isna(r["piyasa_oranı"]):
                    continue
                oc = [mc.get("AvgH"), mc.get("AvgD"), mc.get("AvgA")][i] if kind == "1x2" else [mc.get("Avg>2.5"), mc.get("Avg<2.5")][i]
                rows.append({"match_id": r.match_id, "lig": r.lig, "seçenek": r["seçenek"], "ana_liste": r.get("ana_liste"),
                             "model": float(r.olasılık), "p_ilk": float(p0), "p_kapanış": round(pc[i], 4),
                             "oran_ilk": float(r.piyasa_oranı), "oran_kapanış": oc,
                             "ilk_zaman": str(t0), "kapanış_zaman": str(tc), "saat_aralığı": round((tc - t0).total_seconds() / 3600, 1)})
    df = pd.DataFrame(rows).drop_duplicates(["match_id", "seçenek"]) if rows else pd.DataFrame()
    res = {"açıklama": "Model–ilk piyasa farkının yönü, piyasanın kapanışa kadarki hareketini öngörüyor mu (H29). "
                       "Parasız araştırma; küçük örneklemde karar verilmez.",
           "anlık_görüntü": len(snaps), "karşılaştırılan": int(len(df))}
    if len(df):
        df["fark"] = df.model - df.p_ilk
        df["hareket"] = df.p_kapanış - df.p_ilk
        mv = df[df.hareket.abs() > 1e-9]
        same = (mv.fark * mv.hareket > 0)
        n = int(len(mv))
        k = int(same.sum())
        var = float(((df.fark - df.fark.mean()) ** 2).mean())
        slope = float(((df.fark - df.fark.mean()) * (df.hareket - df.hareket.mean())).mean() / var) if var > 0 else None
        se = math.sqrt(0.25 / n) if n else None
        res.update({
            "maç": int(df.match_id.nunique()),
            "hareket_eden": n,
            "yön_uyumu": round(k / n, 3) if n else None,
            "yön_uyumu_95_aralık": [round(k / n - 1.96 * se, 3), round(k / n + 1.96 * se, 3)] if n else None,
            "eğim(hareket~fark)": round(slope, 3) if slope is not None else None,
            "ortalama_hareket_seçilenlerde": round(float(df[df.ana_liste == True].hareket.mean()), 4)  # noqa: E712
            if (df.ana_liste == True).any() else None,  # noqa: E712
            "oran_kısalan_payı": round(float((df.oran_kapanış < df.oran_ilk).mean()), 3),
            "karar": "yetersiz örneklem (en az 300 hareket eden seçenek gerekli)" if n < 300 else
                     ("model piyasanın hareketini öngörüyor" if se and k / n - 1.96 * se > 0.5 else "öngörü kanıtlanamadı"),
            "örnek": df.tail(20).to_dict("records"),
        })
    return res


def main():
    cmd, log_dir = sys.argv[1], sys.argv[2]
    if cmd == "archive":
        try:
            print("oran geçmişi: eklenen görüntü", archive(log_dir))
        except Exception as e:  # kaynak geçici yoksa günlük işi bozma
            print("oran geçmişi alınamadı:", e)
    elif cmd == "eval":
        r = evaluate(log_dir)
        os.makedirs(os.path.join(log_dir, "bulletin"), exist_ok=True)
        json.dump(r, open(os.path.join(log_dir, "bulletin", "clv.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
        print({k: v for k, v in r.items() if k != "örnek"})


if __name__ == "__main__":
    main()
