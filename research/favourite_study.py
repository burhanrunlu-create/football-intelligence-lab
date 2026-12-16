"""H25: Model (v8 = ½(v1s + v5)) favorileri olduğundan düşük mü tahmin ediyor? (12–14 Aralık kör testinden doğan hipotez)

Geliştirme verisi (6 lig: Süper Lig + 5 büyük lig; mühürlü 2026/27 `devdata.development` ile dışarıda). İleriye doğru:
her test sezonunda model yalnızca önceki sezonlarla kurulur. Oranlar yalnızca referans (kayıt zamanı bilinmiyor; Z5).

Ölçülenler
1. Favori kalibrasyonu: modelin favoriye (piyasa favorisi) verdiği olasılık, piyasanınki ve gerçekleşme; olasılık dilimlerine göre.
2. Ev / deplasman favorisi ayrımı.
3. Düzeltme adayı "keskinleştirme": p_k ∝ p_k^a (a>1 favoriyi güçlendirir). a yalnızca 2021/22–2022/23'te seçilir;
   2023/24–2025/26'da değerlendirilir. Bu sezonlar daha önce kilitli set D/E olarak açıldığı için burada YALNIZCA geliştirme
   doğrulamasıdır; bağımsız doğrulama ileriye dönük gölge kayıtla yapılacaktır (aktif modele alınmaz).
Karar kuralı (sonuçlardan önce): değerlendirme sezonlarında RPS farkının %95 aralığı < 0 ve ≥ 0,0005 iyileşme → "gölge adayı".
"""
from __future__ import annotations

import json
import os

import numpy as np

from dynamics_study import frame
from futbol_lab.evaluation import compare
from futbol_lab.model import LogisticModel, rps
from futbol_lab.schema import outcome
from futbol_lab.versions import market_probs
from model_diagnostics import V1S, v5_probs

HERE = os.path.dirname(os.path.abspath(__file__))
FIT = ["2021/2022", "2022/2023"]
EVAL = ["2023/2024", "2024/2025", "2025/2026"]


def sharpen(p, a):
    q = np.clip(p, 1e-9, 1) ** a
    return q / q.sum(1, keepdims=True)


def build():
    """Geliştirme çerçevesi: (te, P=v8 benzeri model olasılıkları, Q=piyasa, y)."""
    data = frame()
    data["y"] = outcome(data["home_goals"], data["away_goals"])
    data["week"] = data["kickoff"].astype(str).str[:10]
    data["div"] = data.index.str.split("-").str[0]
    te = data[data["season"].isin(FIT + EVAL)].copy()
    P1 = np.full((len(te), 3), np.nan)
    for s in FIT + EVAL:
        tr, m = data[data["season"] < s], (te["season"] == s).to_numpy()
        P1[m] = LogisticModel(V1S).fit(tr).predict_proba(te[m])
    p5 = v5_probs({d: g.index.tolist() for d, g in te.groupby("div")}).loc[te.index].to_numpy(float)
    keep = np.isfinite(p5).all(1) & te[["odds_home", "odds_draw", "odds_away"]].notna().all(1).to_numpy()
    te, P = te[keep], (P1[keep] + p5[keep]) / 2
    Q = market_probs(te, ("odds_home", "odds_draw", "odds_away"))
    return te, P, Q, te["y"].to_numpy()


def main():
    te, P, Q, y = build()
    Y = np.eye(3)[y]
    fav = np.where(Q[:, 0] >= Q[:, 2], 0, 2)
    i = np.arange(len(te))
    pf, qf, yf = P[i, fav], Q[i, fav], Y[i, fav]
    out = {"maç": int(len(te)), "sezonlar": FIT + EVAL, "favori_dilimleri": [], "ev_deplasman_favorisi": {}}
    for lo, hi in [(0, .45), (.45, .55), (.55, .65), (.65, .75), (.75, 1.01)]:
        m = (qf >= lo) & (qf < hi)
        out["favori_dilimleri"].append({"piyasa_favori_olasılığı": f"{lo:.2f}–{min(hi, 1):.2f}", "maç": int(m.sum()), "model": round(float(pf[m].mean()), 3),
                                         "piyasa": round(float(qf[m].mean()), 3), "gerçekleşen": round(float(yf[m].mean()), 3)})
    for k, lab in ((0, "ev sahibi favori"), (2, "deplasman favori")):
        m = fav == k
        out["ev_deplasman_favorisi"][lab] = {"maç": int(m.sum()), "model": round(float(pf[m].mean()), 3), "piyasa": round(float(qf[m].mean()), 3),
                                              "gerçekleşen": round(float(yf[m].mean()), 3)}
    strong = qf >= .6
    out["güçlü_favori(piyasa≥%60)"] = {"maç": int(strong.sum()), "model−gerçekleşen": round(float((pf[strong] - yf[strong]).mean()), 4),
                                       "piyasa−gerçekleşen": round(float((qf[strong] - yf[strong]).mean()), 4)}
    # Keskinleştirme: a yalnızca FIT sezonlarında seçilir
    fit = te["season"].isin(FIT).to_numpy()
    grid = np.round(np.arange(0.85, 1.41, 0.025), 3)
    a_best = float(grid[np.argmin([rps(sharpen(P[fit], a), y[fit]).mean() for a in grid])])
    ev = ~fit
    base, new = rps(P[ev], y[ev]), rps(sharpen(P[ev], a_best), y[ev])
    c = compare(base, new, 0.0005, "RPS", blocks=te["week"].to_numpy()[ev], n_boot=2000)
    out["keskinleştirme"] = {"a(2021/22–2022/23'te seçildi)": a_best, "değerlendirme_maçı": int(ev.sum()),
                             "RPS_farkı": round(float(c.diff), 5), "%95": [round(float(c.ci_low), 5), round(float(c.ci_high), 5)],
                             "sezonlara_göre": {s: round(float((rps(sharpen(P[m], a_best), y[m]) - rps(P[m], y[m])).mean()), 5)
                                                for s in EVAL for m in [(te["season"] == s).to_numpy()]},
                             "karar": "gölge adayı" if c.ci_high < 0 and c.diff <= -0.0005 else "desteklenmedi / belirsiz"}
    out["model_piyasa_RPS"] = {"model": round(float(rps(P, y).mean()), 4), "piyasa": round(float(rps(Q, y).mean()), 4)}
    json.dump(out, open(os.path.join(HERE, "results", "favourite_study.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=1))
