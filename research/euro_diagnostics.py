"""Avrupa kupası modeli (M2, dondurulmuş parametreler) — YALNIZCA geliştirme sezonlarında (2018/19–2022/23) tanı.

Soru: bağımsız testte görülen "ev sahibi galibiyeti düşük tahmin ediliyor" bulgusu geliştirme verisinde de var mı,
hangi koşulda yoğunlaşıyor (turnuva, aşama, sezon, güç farkı, tarafsız saha)? Test sezonları burada kullanılmaz;
bir düzeltme önerilirse, geliştirmenin ilk yarısında ayarlanıp ikinci yarısında sınanır ve test için yeni ön kayıt gerekir.
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import euro_crossleague as ec  # noqa: E402

M2 = {"H": 60, "theta": 100, "KL": 24, "s": 1.25}
KNOCK = ("round of 16", "quarter", "semi", "final", "playoff", "knockout", "achtel", "viertel", "halb", "sechzehntel", "zwischen")


def stage_group(s):
    s = s.lower()
    return "eleme" if any(k in s for k in KNOCK) and "league" not in s and "group" not in s and "gruppe" not in s else "grup/lig"


def calib(P, Y, m):
    if m.sum() == 0:
        return None
    return {"n": int(m.sum()), "ev_tahmin": round(float(P[m, 0].mean()), 3), "ev_gerçek": round(float(Y[m, 0].mean()), 3),
            "beraberlik_tahmin": round(float(P[m, 1].mean()), 3), "beraberlik_gerçek": round(float(Y[m, 1].mean()), 3),
            "dep_tahmin": round(float(P[m, 2].mean()), 3), "dep_gerçek": round(float(Y[m, 2].mean()), 3)}


def main():
    cups, dom = ec.load_cups(), ec.load_domestic()
    hist, names = ec.domestic_elo(dom), ec.build_names(cups, dom)
    feats = []
    for r in cups.itertuples():
        f = []
        for t, c in ((r.home, r.hc), (r.away, r.ac)):
            div, nm = ec.COUNTRY_DIV.get(c), names.get((t, c))
            f.append(ec.rating_before(hist, (div, nm), pd.Timestamp(r.date)) if (div and nm) else None)
        feats.append(f)
    P, _ = ec.run(cups, feats, 2, M2)
    Y = np.eye(3)[np.where(cups.hg > cups.ag, 0, np.where(cups.hg == cups.ag, 1, 2))]
    dev = cups.season.isin(ec.DEV).values
    sg = cups.stage.map(stage_group).values
    rep = {"model": "M2 (dondurulmuş)", "kapsam": "yalnızca geliştirme sezonları " + ", ".join(ec.DEV), "genel": calib(P, Y, dev)}
    rep["turnuva"] = {c: calib(P, Y, dev & (cups.comp == c).values) for c in ("cl", "el", "conf")}
    rep["aşama"] = {g: calib(P, Y, dev & (sg == g)) for g in ("grup/lig", "eleme")}
    rep["sezon"] = {s: calib(P, Y, dev & (cups.season == s).values) for s in ec.DEV}
    rep["tarafsız_final"] = calib(P, Y, dev & cups.neutral.values)
    both = np.array([a is not None and b is not None for a, b in feats])
    rep["iki_takımın_ligi_kapsanıyor"] = {"evet": calib(P, Y, dev & both), "hayır": calib(P, Y, dev & ~both)}
    bins = [0, .2, .35, .5, .65, 1.01]
    rep["ev_olasılığı_aralığı"] = {f"{a:.2f}-{b:.2f}": calib(P, Y, dev & (P[:, 0] >= a) & (P[:, 0] < b)) for a, b in zip(bins[:-1], bins[1:])}
    # Eleme turlarında ilk/ikinci maç: aynı iki takımın aynı aşamadaki ikinci karşılaşması ("rövanş")
    key = cups.apply(lambda r: (r.season, r.comp, r.stage, frozenset((r.home, r.away))), axis=1)
    leg = key.groupby(key).cumcount().values + 1
    ko = dev & (sg == "eleme") & ~cups.neutral.values
    rep["eleme_ayak"] = {"ilk_maç": calib(P, Y, ko & (leg == 1)), "rövanş": calib(P, Y, ko & (leg == 2))}
    # Yalnızca-ayar denemesi: H'yi geliştirme ilk yarısında (2018/19–2020/21) yeniden seç, ikinci yarısında (2021/22–2022/23) ölç
    early = cups.season.isin(ec.DEV[:3]).values
    late = cups.season.isin(ec.DEV[3:]).values
    res = {}
    for H in (40, 60, 80, 100, 120):
        Pp, _ = ec.run(cups, feats, 2, {**M2, "H": H})
        res[H] = (float(ec.scores(Pp, cups, early)[0].mean()), float(ec.scores(Pp, cups, late)[0].mean()), Pp)
    bestH = min(res, key=lambda h: res[h][0])
    d = ec.scores(res[bestH][2], cups, late)[0] - ec.scores(P, cups, late)[0]
    rng = np.random.default_rng(3)
    bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(2000)]
    rep["ev_avantajı_yeniden_ayar"] = {"ilk_yarıda_seçilen_H": bestH, "ilk_yarı_RPS": {h: round(v[0], 5) for h, v in res.items()},
                                       "ikinci_yarı_RPS_farkı(yeni−M2)": round(float(d.mean()), 5),
                                       "yüzde95": [round(float(np.percentile(bs, 2.5)), 5), round(float(np.percentile(bs, 97.5)), 5)],
                                       "ikinci_yarı_ev_tahmin_gerçek": calib(res[bestH][2], Y, late)}
    out = os.path.join(HERE, "results", "euro_diagnostics.json")
    json.dump(rep, open(out, "w"), ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
