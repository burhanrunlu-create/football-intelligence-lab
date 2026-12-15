"""12–14 Aralık kör test sonuçlarının maç bazlı analizi (hipotez üretimi; model DEĞİŞTİRİLMEZ).

Aynı maçın birçok seçeneği birbirine bağımlıdır; bu yüzden bütün belirsizlik aralıkları MAÇ bazında önyüklenir.
Bulgular yalnızca hipotez üretir; sınanması tarihsel geliştirme verisinde yapılır (research/FINDINGS.md §16).
Kullanım: python research/blind_test_analysis.py <rapor.json> [<rapor.json> ...]
"""
from __future__ import annotations

import json
import math
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def boot(vals_by_match, stat, n=4000, seed=5):
    rng = np.random.default_rng(seed)
    k = len(vals_by_match)
    out = []
    for _ in range(n):
        idx = rng.integers(0, k, k)
        out.append(stat([vals_by_match[i] for i in idx]))
    return [round(float(np.percentile(out, 2.5)), 4), round(float(np.percentile(out, 97.5)), 4)]


def rps(p, y):
    c = np.cumsum(p)[:2] - np.cumsum(y)[:2]
    return float((c ** 2).sum() / 2)


def main(paths):
    M = []
    for p in paths:
        rep = json.load(open(p, encoding="utf-8"))
        for e in rep["maçlar"]:
            if e.get("durum") != "sonuçlandı":
                continue
            m = re.match(r"(\d+)-(\d+)", e["sonuç"])
            hg, ag = int(m[1]), int(m[2])
            rec = {"gün": rep["gün"], "lig": e["lig"], "tür": "maç önü" if e["tahmin_türü"].startswith("maç önü") else "sonradan",
                   "y": np.eye(3)[0 if hg > ag else 1 if hg == ag else 2], "hg": hg, "ag": ag, "türler": e.get("türler", {}),
                   "skor_ilk3": e.get("skor_ilk3")}
            if e.get("model_1x2"):
                rec["p"] = np.array([e["model_1x2"][k] for k in ("MS 1", "MS X", "MS 2")])
                o = e.get("piyasa_1x2_oranları") or []
                if len(o) == 3 and all(o):
                    q = 1 / np.array(o, float)
                    rec["q"] = q / q.sum()
            M.append(rec)
    out = {"maç": len(M), "günler": sorted({m["gün"] for m in M}), "1x2_olasılığı_olan": sum("p" in m for m in M),
           "piyasa_oranı_olan": sum("q" in m for m in M)}
    X = [m for m in M if "p" in m and "q" in m]
    # 1) Bağımsız örneklem: maç bazında model−piyasa RPS farkı
    d = [rps(m["p"], m["y"]) - rps(m["q"], m["y"]) for m in X]
    out["örneklem"] = {"bağımsız_birim": "maç", "n": len(X), "model−piyasa_RPS": round(float(np.mean(d)), 4), "%95(maç önyükleme)": boot(d, np.mean),
                       "not": "Seçenek sayısı (~1500) değil maç sayısı bağımsız örneklemdir; 145 maçla ±0,01 RPS farkı ayırt edilemez."}
    # 2) Lig bazında (maç sayısıyla)
    out["lige_göre"] = {}
    for lg in sorted({m["lig"] for m in X}):
        g = [m for m in X if m["lig"] == lg]
        dd = [rps(m["p"], m["y"]) - rps(m["q"], m["y"]) for m in g]
        out["lige_göre"][lg] = {"maç": len(g), "model−piyasa_RPS": round(float(np.mean(dd)), 4)}
    # 3) Favori / favori olmayan: piyasa favorisi
    fav_rows = []
    for m in X:
        f = int(np.argmax(m["q"][[0, 2]])) * 2
        fav_rows.append({"piyasa_favori_olasılığı": m["q"][f], "model_favori_olasılığı": m["p"][f], "kazandı": m["y"][f]})
    def grp(lo, hi):
        g = [r for r in fav_rows if lo <= r["piyasa_favori_olasılığı"] < hi]
        return {"maç": len(g), "piyasa": round(float(np.mean([r["piyasa_favori_olasılığı"] for r in g])), 3) if g else None,
                "model": round(float(np.mean([r["model_favori_olasılığı"] for r in g])), 3) if g else None,
                "gerçekleşen": round(float(np.mean([r["kazandı"] for r in g])), 3) if g else None}
    out["favori_kazanma"] = {"güçlü favori (≥%60)": grp(.6, 1.01), "orta favori (%45–60)": grp(.45, .6), "denk (<%45)": grp(0, .45)}
    # 4) Ev / deplasman sapması
    P, Q, Y = np.array([m["p"] for m in X]), np.array([m["q"] for m in X]), np.array([m["y"] for m in X])
    out["ev_deplasman"] = {"model(1/X/2)": [round(float(v), 3) for v in P.mean(0)], "piyasa(1/X/2)": [round(float(v), 3) for v in Q.mean(0)],
                           "gerçekleşen(1/X/2)": [round(float(v), 3) for v in Y.mean(0)],
                           "ev_galibiyeti_%95(maç önyükleme)": boot(list(Y[:, 0]), np.mean)}
    # 5) Model–piyasa farkının büyüklüğüne göre (en büyük fark hangi sonuçta)
    rows = []
    for m in X:
        k = int(np.argmax(np.abs(m["p"] - m["q"])))
        rows.append((m["p"][k] - m["q"][k], k, rps(m["p"], m["y"]) - rps(m["q"], m["y"])))
    out["model_piyasa_ayrışması"] = []
    for lo, hi, lab in [(0, .04, "<4 puan"), (.04, .08, "4–8 puan"), (.08, 1, "≥8 puan")]:
        g = [r for r in rows if lo <= abs(r[0]) < hi]
        if g:
            out["model_piyasa_ayrışması"].append({"en_büyük_fark": lab, "maç": len(g), "model−piyasa_RPS": round(float(np.mean([r[2] for r in g])), 4),
                                                  "farkın_olduğu_sonuç(1/X/2 sayısı)": [sum(r[1] == j for r in g) for j in range(3)],
                                                  "modelin_daha_iyimser_olduğu": sum(r[0] > 0 for r in g)})
    # 6) Skor: en olası skor isabeti — binom testi
    S = [m for m in M if m.get("skor_ilk3")]
    hit = sum(f'{m["hg"]}-{m["ag"]}' == m["skor_ilk3"][0] for m in S)
    exp_p = 0.121  # rapordaki ortalama en olası skor olasılığı
    n = len(S)
    pval = sum(math.comb(n, k) * exp_p ** k * (1 - exp_p) ** (n - k) for k in range(0, hit + 1))
    goals = np.array([m["hg"] + m["ag"] for m in S])
    out["skor"] = {"maç": n, "en_olası_skor_tuttu": hit, "beklenen": round(n * exp_p, 1), "tek_yönlü_p(bu kadar az ya da daha az)": round(pval, 3),
                   "maç_başı_gol": round(float(goals.mean()), 2), "3+_gol_oranı": round(float((goals >= 3).mean()), 3),
                   "en_olası_skor_dağılımı": {s: sum(m["skor_ilk3"][0] == s for m in S) for s in sorted({m["skor_ilk3"][0] for m in S})},
                   "gerçek_skor_dağılımı(ilk 8)": dict(sorted({f'{m["hg"]}-{m["ag"]}': sum(f'{x["hg"]}-{x["ag"]}' == f'{m["hg"]}-{m["ag"]}' for x in S) for m in S}.items(), key=lambda x: -x[1])[:8])}
    # 7) Zaman içinde (gün bazında)
    out["güne_göre"] = {}
    for g in out["günler"]:
        gx = [m for m in X if m["gün"] == g]
        if gx:
            out["güne_göre"][g] = {"maç": len(gx), "model_RPS": round(float(np.mean([rps(m["p"], m["y"]) for m in gx])), 4),
                                   "piyasa_RPS": round(float(np.mean([rps(m["q"], m["y"]) for m in gx])), 4)}
    return out


if __name__ == "__main__":
    o = main(sys.argv[1:])
    json.dump(o, open(os.path.join(HERE, "results", "blind_test_analysis_2026-12-12_14.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x))
    print(json.dumps(o, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x)))
