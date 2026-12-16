"""H25b: yalnızca favoriye uygulanan düzeltme (ön kayıt — sonuçlardan önce yazıldı, 16 Aralık 2026).

H25'te model güçlü favorileri ~5 puan düşük tahmin etti; bütün olasılıkları keskinleştirmek fayda sağlamadı.
Aday: modelin KENDİ favorisinin (ev ya da deplasman; beraberlik hariç) logitine δ eklenir; kalan iki sonuç aradaki oranı
koruyarak ölçeklenir (beraberlik payı korunur). Piyasa favorisi kullanılmaz: tarihsel oranların ne zaman bilindiği belli değil (Z5).
δ ve uygulama eşiği t (modelin favoriye verdiği olasılık ≥ t) yalnızca 2021/22–2022/23'te seçilir; 2023/24–2025/26'da
değerlendirilir. Bu sezonlar daha önce kilitli set D/E olarak açıldığı için sonuç YALNIZCA geliştirme doğrulamasıdır.
Karar kuralı: değerlendirmede RPS farkının %95 aralığı < 0, fark ≤ −0,0005 ve üç sezonun en az ikisinde iyileşme →
"gölge adayı" (aktif modele alınmaz; ileriye dönük gölge kayıtla bağımsız doğrulanır). Aksi halde "desteklenmedi".
"""
from __future__ import annotations

import json
import os

import numpy as np

from favourite_study import EVAL, FIT, HERE, build
from futbol_lab.evaluation import compare
from futbol_lab.model import rps


def shift(P, delta, t):
    P = P.copy()
    i = np.arange(len(P))
    fav = np.where(P[:, 0] >= P[:, 2], 0, 2)
    pf = P[i, fav]
    m = pf >= t
    lf = np.log(pf / (1 - pf)) + delta
    nf = 1 / (1 + np.exp(-lf))
    scale = (1 - nf) / (1 - pf)
    Q = P * scale[:, None]
    Q[i, fav] = nf
    P[m] = Q[m]
    return P


def main():
    te, P, Q, y = build()
    fit = te["season"].isin(FIT).to_numpy()
    grid = [(d, t) for d in np.round(np.arange(0.0, 0.41, 0.05), 2) for t in (0.0, 0.5, 0.6, 0.7)]
    score = {g: float(rps(shift(P[fit], *g), y[fit]).mean()) for g in grid}
    d, t = min(score, key=score.get)
    ev = ~fit
    base, new = rps(P[ev], y[ev]), rps(shift(P[ev], d, t), y[ev])
    c = compare(base, new, 0.0005, "RPS", blocks=te["week"].to_numpy()[ev], n_boot=2000)
    per = {s: round(float((rps(shift(P[m], d, t), y[m]) - rps(P[m], y[m])).mean()), 5)
           for s in EVAL for m in [(te["season"] == s).to_numpy()]}
    i = np.arange(len(P))
    fav = np.where(P[:, 0] >= P[:, 2], 0, 2)
    strong = (P[i, fav] >= 0.6) & ev
    P2 = shift(P, d, t)
    out = {"ön_kayıt": "research/favourite_shift.py başındaki açıklama", "δ": float(d), "eşik_t": float(t),
           "değerlendirme_maçı": int(ev.sum()), "RPS_farkı": round(float(c.diff), 5),
           "%95": [round(float(c.ci_low), 5), round(float(c.ci_high), 5)], "sezonlara_göre": per,
           "güçlü_model_favorisi(≥%60)": {"maç": int(strong.sum()), "önce_model": round(float(P[i, fav][strong].mean()), 3),
                                          "sonra_model": round(float(P2[i, fav][strong].mean()), 3),
                                          "gerçekleşen": round(float((y[strong] == fav[strong]).mean()), 3),
                                          "piyasa": round(float(Q[i, fav][strong].mean()), 3)},
           "karar": "gölge adayı" if c.ci_high < 0 and c.diff <= -0.0005 and sum(v < 0 for v in per.values()) >= 2
           else "desteklenmedi / belirsiz"}
    json.dump(out, open(os.path.join(HERE, "results", "favourite_shift.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=1))
