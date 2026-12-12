"""Takım karakteri: takımlar öne geçince, geriye düşünce, berabereyken, ilk/son dakikalarda, eksik/fazla
oyuncuyla ve güçlü/zayıf rakibe karşı GENEL davranıştan farklı mı üretiyor?

Veri: StatsBomb 2015/16 beş lig (takım başına ~38 maç; güncel sette takım başına maç sayısı yetersiz).
Yöntem: her takım-maç zaman bölümlere ayrılır (skor durumu, kırmızı kart, 15. ve 75. dakika sınırları).
Beklenen gol hızı = maç öncesi λ (yalnızca geçmiş xG'den) × genel çarpanlar. Takıma özgü çarpan büzülerek
(k=8 beklenen gol önseli) sezonun ilk yarısında öğrenilir, ikinci yarısında gol ve gerçek xG üretimini tahminde sınanır.
Takımın genel düzeyi çıkarılır (yalnızca biçim sınanır). Her boyut ayrı sınanır; çoklu test için Benjamini–Hochberg uygulanır."""
import json
import os
from collections import defaultdict

import numpy as np
import pandas as pd

from sb_common import prep
from statsbomb import load
from futbol_lab.inplay import segments

HERE = os.path.dirname(os.path.abspath(__file__))
DIMS = ["durum", "evre", "oyuncu", "rakip"]
K = 8.0


def table(D, P):
    sh = P["shots"]
    shots = {k: g[["minute", "side", "xg"]].to_numpy() for k, g in sh.groupby("match_id")}
    med = np.median([r["lam_h"] / r["lam_a"] for r in P["recs"]])
    rows = []
    for r in P["recs"]:
        segs = segments(r["goals"], r["reds"], r["end"])
        cuts = []
        for s, e, gd, rd in segs:
            pts = sorted({s, e, *[c for c in (15.0, 75.0) if s < c < e]})
            cuts += [(a, b, gd, rd) for a, b in zip(pts[:-1], pts[1:])]
        S = shots.get(r["id"], np.empty((0, 3), dtype=object))
        for side, team, lam, sgn in (("h", r["home"], r["lam_h"], 1), ("a", r["away"], r["lam_a"], -1)):
            strong_opp = (r["lam_h"] / r["lam_a"]) ** sgn < med
            for a, b, gd, rd in cuts:
                g = sum(1 for m, s_ in r["goals"] if s_ == side and a < m <= b) if a > 0 else sum(1 for m, s_ in r["goals"] if s_ == side and a <= m <= b)
                x = float(sum(row[2] for row in S if row[1] == side and a <= row[0] < b))
                tg, tr = gd * sgn, rd * sgn
                rows.append(dict(match=r["id"], league=r["league"], date=r["date"], team=team, dur=b - a, base=lam / r["end"] * (b - a),
                                 g=g, x=x, durum="önde" if tg > 0 else "geride" if tg < 0 else "berabere",
                                 evre="ilk15" if b <= 15 else "son15+" if a >= 75 else "orta",
                                 oyuncu="eksik" if tr > 0 else "fazla" if tr < 0 else "eşit",
                                 rakip="güçlü" if strong_opp else "zayıf"))
    T = pd.DataFrame(rows)
    T = T[T.dur > 0]
    # sezon içi zaman ayrımı (lig bazında tarih medyanı)
    T["test"] = T.groupby("league")["date"].transform(lambda d: d > d.median())
    return T


def fit_generic(tr, target):
    mult = {d: defaultdict(lambda: 1.0) for d in DIMS}
    for _ in range(8):
        for d in DIMS:
            e = tr.base * np.prod([tr[o].map(mult[o]).astype(float) for o in DIMS if o != d], axis=0)
            g = tr.groupby(d).apply(lambda s: s[target].sum() / e[s.index].sum())
            mult[d] = defaultdict(lambda: 1.0, g.to_dict())
    return mult


def mu(T, mult):
    return T.base * np.prod([T[o].map(mult[o]).astype(float) for o in DIMS], axis=0)


def nll(y, m):
    return m - y * np.log(np.maximum(m, 1e-9))


def bh(p):
    p = np.asarray(p); n = len(p); o = np.argsort(p)
    q = np.empty(n); q[o] = np.minimum.accumulate((p[o] * n / np.arange(1, n + 1))[::-1])[::-1]
    return np.minimum(q, 1)


def main():
    D = load("2015")
    P = prep(D)
    T = table(D, P)
    tr, te = T[~T.test], T[T.test].copy()
    out = {"not": __doc__.strip(), "bölüm": int(len(T)), "test_maçı": int(te.match.nunique())}
    res, pvals = {}, []
    for target in ("g", "x"):
        mult = fit_generic(tr, target)
        out[f"genel_çarpanlar_{target}"] = {d: {k: round(v, 3) for k, v in mult[d].items()} for d in DIMS}
        e_tr = mu(tr, mult)
        m_te = mu(te, mult)
        base_loss = nll(te[target], m_te)
        for d in DIMS:
            tt = tr.assign(e=e_tr)
            agg = tt.groupby(["team", d]).agg(G=(target, "sum"), E=("e", "sum"))
            raw = (agg.G + K) / (agg.E + K)
            # Yalnızca biçim: takımın genel düzeyi (maç öncesi λ'nın sezon başında geride kalması) çıkarılır,
            # takım içinde beklenen ağırlıklı ortalama 1'e normalize edilir.
            lvl = (raw * agg.E).groupby(level=0).sum() / agg.E.groupby(level=0).sum()
            tm = (raw / lvl.reindex(raw.index.get_level_values(0)).to_numpy()).to_dict()
            adj = np.array([tm.get((t, v), 1.0) for t, v in zip(te.team, te[d])])
            new_loss = nll(te[target], m_te * adj)
            per = pd.DataFrame({"m": te.match, "d": new_loss - base_loss}).groupby("m").d.sum().to_numpy()
            rng = np.random.default_rng(0)
            boots = per[rng.integers(0, len(per), (2000, len(per)))].mean(1)
            p = float(min(1, 2 * min((boots <= 0).mean(), (boots >= 0).mean())))
            pvals.append(p)
            spread = float(np.std([v for v in tm.values()]))
            res[f"{d}|{'gol' if target == 'g' else 'xG'}"] = {"fark(maç başı kayıp, yeni−genel)": round(float(per.mean()), 5),
                "aralık": [round(float(np.percentile(boots, 2.5)), 5), round(float(np.percentile(boots, 97.5)), 5)], "p": round(p, 4),
                "takım_çarpanı_yayılımı(sd)": round(spread, 3)}
    for (k, v), q in zip(res.items(), bh(pvals)):
        v["BH_q"] = round(float(q), 4)
        v["sonuç"] = "takıma özgü karakter tahmine katkı sağlıyor" if v["fark(maç başı kayıp, yeni−genel)"] < 0 and q < 0.05 else \
                     "takıma özgü karakter tahmini kötüleştiriyor" if v["fark(maç başı kayıp, yeni−genel)"] > 0 and q < 0.05 else "ayırt edilemedi"
    out["boyutlar"] = res
    # örnek: en belirgin önde/geride karakteri (tüm sezon, gerçek xG, büzülmüş) — tanımlayıcı
    mult = fit_generic(T, "x")
    tt = T.assign(e=mu(T, mult))
    agg = tt.groupby(["team", "durum"]).agg(G=("x", "sum"), E=("e", "sum"))
    ch = ((agg.G + K) / (agg.E + K)).unstack()
    ch = ch.div((ch * agg.E.unstack()).sum(1) / agg.E.unstack().sum(1), axis=0)
    out["örnek_takım_karakterleri(xG, tanımlayıcı)"] = {"öndeyken_en_çok_üreten": ch["önde"].nlargest(5).round(2).to_dict(),
                                                       "öndeyken_en_çok_geri_çekilen": ch["önde"].nsmallest(5).round(2).to_dict(),
                                                       "gerideyken_en_çok_üreten": ch["geride"].nlargest(5).round(2).to_dict()}
    json.dump(out, open(os.path.join(HERE, "results", "team_character.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(out["boyutlar"], ensure_ascii=False, indent=0))


if __name__ == "__main__":
    main()
