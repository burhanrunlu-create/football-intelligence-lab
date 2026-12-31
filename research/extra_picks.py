"""Ek tercihler (parasız, kasalara girmez): oranı ücretsiz kaynakta olmayan ama yüksek oranlı türler.

Türler ve neden seçildikleri (ileriye dönük günlük, 10–29 Aralık 2026):
- Ev 1,5 Üst / Dep 1,5 Üst: iyi ayarlı (model %44 / gerçek %46; %35 / %38).
- 3,5 Üst: model düşük tahmin ediyor (%29 / %36) — "en az oran" bu yüzden temkinli (yüksek) kalır.
- MS 1 & 2,5 Üst, MS 2 & 2,5 Üst: aynı skor dağılımından koşullu olasılık × bültendeki MS olasılığı; YENİ, sınanmadı.
- İY 1,5 Üst bilerek YOK: model belirgin düşük tahmin ediyor (%35 / %46), sabit tahminden kötü (H31).

Gerçek oran yok: her tercih için "en az oran" = 1 / olasılık verilir; kullanıcı kendi gördüğü oranla karşılaştırır.
Seçimler günde bir kez sabitlenir (sha256), sonradan değiştirilmez; sonuçlar daily_tests raporlarından değerlendirilir.

Kullanım: python research/extra_picks.py auto <log_dir>
"""
import datetime as dt
import glob
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from futbol_lab.markets import joint  # noqa: E402

TÜRLER = {
    "Ev 1,5 Üst": "iyi ayarlı (ileriye dönük 290 maç: model %44, gerçek %46)",
    "Dep 1,5 Üst": "iyi ayarlı, hafif düşük tahmin (312 maç: model %35, gerçek %38)",
    "3,5 Üst": "model düşük tahmin ediyor (312 maç: model %29, gerçek %36); gerçek olasılık muhtemelen daha yüksek",
    "MS 1 & 2,5 Üst": "yeni kombinasyon, henüz sınanmadı",
    "MS 2 & 2,5 Üst": "yeni kombinasyon, henüz sınanmadı",
}
OLASILIK = (0.35, 0.70)  # en az oran ≈ 1,43–2,86: düşük oranlı "garanti görünen" seçenekler yok
EN_FAZLA = 8


def _kg(lh, la, p_over):
    lo, hi = 0.3, 3.0
    for _ in range(40):
        mid = (lo + hi) / 2
        t = joint(lh * mid, la * mid)["toplam_gol"]
        (lo, hi) = (mid, hi) if 1 - t[:3].sum() < p_over else (lo, mid)
    return (lo + hi) / 2


def combos(m, P):
    """MS & 2,5 Üst: skor dağılımından P(üst | sonuç) × bültendeki P(sonuç)."""
    lh, la = m["λ"]
    if "2,5 Üst" not in P:
        return {}
    k = _kg(lh, la, P["2,5 Üst"])
    j = joint(lh * k, la * k)
    ft = j.get("skor") if j.get("skor") is not None else None
    if ft is None:
        return {}
    ii, jj = np.indices(ft.shape)
    over = (ii + jj) > 2
    out = {}
    for name, mask in (("MS 1", ii > jj), ("MS 2", ii < jj)):
        if name in P and ft[mask].sum() > 0:
            out[f"{name} & 2,5 Üst"] = float(P[name] * ft[mask & over].sum() / ft[mask].sum())
    return out


def freeze(day, bull_p, root):
    d = Path(root) / day
    if (d / "picks.json").exists():
        return json.loads((d / "picks.json").read_text())
    b = json.loads(Path(bull_p).read_text())
    now = dt.datetime.now(dt.timezone.utc)
    end = now + dt.timedelta(hours=24)
    by = {}
    for s in b["seçenekler"]:
        by.setdefault(s["match_id"], {})[s["seçenek"]] = s
    rows = []
    for m in b["maçlar"]:
        ko = dt.datetime.fromisoformat(m["başlama_utc"])
        if not (now < ko <= end) or m.get("veri_yeterliliği") != "yüksek":
            continue
        S = by.get(m["match_id"], {})
        P = {k: v["olasılık"] for k, v in S.items()}
        P.update(combos(m, P))
        best = None
        for t in TÜRLER:
            p = P.get(t)
            if p is not None and OLASILIK[0] <= p <= OLASILIK[1] and (best is None or p > best[1]):
                best = (t, p)
        if best:
            t, p = best
            rows.append({"match_id": m["match_id"], "lig": m["lig"], "ev": m["ev"], "deplasman": m["deplasman"],
                         "başlama_utc": m["başlama_utc"], "seçenek": t, "olasılık": round(p, 4),
                         "en_az_oran": round(1 / p + 0.005, 2), "güvenilirlik": TÜRLER[t]})
    rows.sort(key=lambda r: -r["olasılık"])
    out = {"gün": day, "sabitlendi_utc": now.isoformat(timespec="seconds"), "bülten": b.get("üretildi"),
           "not": "Kasalara girmez. Gerçek oran yok; 'en az oran' = 1/olasılık. Bahis sitesindeki oran bunun üstündeyse model açısından değerli olabilir. Gerçek para yok.",
           "tercihler": rows[:EN_FAZLA]}
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    d.mkdir(parents=True, exist_ok=True)
    (d / "picks.json").write_text(txt)
    (d / "picks.sha256").write_text(hashlib.sha256(txt.encode()).hexdigest() + "\n")
    return out


def won(sel, h, a):
    t = h + a
    return {"Ev 1,5 Üst": h > 1, "Dep 1,5 Üst": a > 1, "3,5 Üst": t > 3,
            "MS 1 & 2,5 Üst": h > a and t > 2, "MS 2 & 2,5 Üst": a > h and t > 2}[sel]


def results(tests_dir):
    res = {}
    for f in glob.glob(str(Path(tests_dir) / "*" / "report.json")):
        for e in json.loads(Path(f).read_text()).get("maçlar", []):
            mm = re.match(r"(\d+)-(\d+)", e.get("sonuç") or "")
            if mm:
                res[(e["ev"], e["deplasman"], e["başlama_utc"][:10])] = (int(mm[1]), int(mm[2]))
    man = Path(__file__).resolve().parent / "manual_results.json"
    if man.exists():  # izinli kaynak yoksa kaynağı işaretli kullanıcı bildirimi
        for m in json.loads(man.read_text())["maçlar"]:
            res.setdefault((m["ev"], m["deplasman"], m["tarih"]), tuple(m["ms"]))
    return res


def evaluate(root, tests_dir):
    res = results(tests_dir)
    allr, by = [], {}
    for pp in sorted(Path(root).glob("*/picks.json")):
        txt = pp.read_text()
        assert hashlib.sha256(txt.encode()).hexdigest() == (pp.parent / "picks.sha256").read_text().strip(), f"{pp} değişmiş"
        for r in json.loads(txt)["tercihler"]:
            g = res.get((r["ev"], r["deplasman"], r["başlama_utc"][:10]))
            r = {**r, "gün": pp.parent.name, "sonuç": None if g is None else f"{g[0]}-{g[1]}",
                 "durum": "bekliyor" if g is None else ("tuttu" if won(r["seçenek"], *g) else "tutmadı")}
            allr.append(r)
    for r in allr:
        if r["durum"] == "bekliyor":
            continue
        s = by.setdefault(r["seçenek"], {"n": 0, "tuttu": 0, "olasılık_top": 0.0, "brier_top": 0.0})
        o = r["durum"] == "tuttu"
        s["n"] += 1; s["tuttu"] += o; s["olasılık_top"] += r["olasılık"]; s["brier_top"] += (r["olasılık"] - o) ** 2
    özet = {k: {"n": v["n"], "tuttu": v["tuttu"], "isabet": round(v["tuttu"] / v["n"], 3),
                "model_ort": round(v["olasılık_top"] / v["n"], 3), "Brier": round(v["brier_top"] / v["n"], 4)} for k, v in by.items()}
    out = {"güncellendi_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "türe_göre": özet, "tercihler": allr}
    (Path(root) / "özet.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def auto(log_dir):
    log = Path(log_dir)
    root = log / "extra_picks"
    root.mkdir(parents=True, exist_ok=True)
    day = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date().isoformat()
    evaluate(root, log / "daily_tests")
    freeze(day, log / "bulletin" / "latest.json", root)
    return evaluate(root, log / "daily_tests")


if __name__ == "__main__":
    if sys.argv[1] == "auto":
        o = auto(sys.argv[2])
        print(json.dumps(o["türe_göre"], ensure_ascii=False))
