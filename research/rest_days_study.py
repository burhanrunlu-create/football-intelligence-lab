"""Dinlenme süresi / fikstür yoğunluğu hipotezi (H-dinlenme): iki takım arasındaki dinlenme farkı, piyasanın (ve modelin)
öngördüğünün ötesinde sonuca etki eder mi?
* Yalnızca geliştirme sezonları (≤ 2024/25). Mühürlü ve onay setleri dışlanır.
* Dinlenme = takımın bir önceki LİG maçından bu yana gün. Kupa ve Avrupa maçları kaynakta yok → bu bir VEKİL ölçüttür;
  gerçek yorgunluğu eksik ölçer (özellikle Avrupa kupası oynayan takımlarda).
* Ölçüt: artık = gerçekleşen − olasılık (ev galibiyeti ve 2,5 üst), hem piyasa ortalaması hem v5 benzeri basit gol modeli yerine
  doğrudan piyasa kullanılır: piyasanın fiyatlamadığı bir etki yoksa modele eklemenin pratik faydası da olamaz.
* Çoklu karşılaştırma: 4 dinlenme-farkı dilimi × 2 hedef = 8 test → Benjamini–Hochberg."""
import glob, json, os
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEV = {"1718", "1819", "1920", "2021", "2122", "2223", "2324", "2425"}
rows = []
for f in sorted(glob.glob(os.path.join(ROOT, "data", "raw", "*_*.csv"))):
    div, s = os.path.basename(f)[:-4].rsplit("_", 1)
    if s not in DEV:
        continue
    d = pd.read_csv(f, encoding="latin1", on_bad_lines="skip")
    need = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "AvgH", "AvgD", "AvgA", "Avg>2.5", "Avg<2.5"]
    if not set(need) <= set(d.columns):
        continue
    d = d.dropna(subset=need).copy()
    d["t"] = pd.to_datetime(d.Date, dayfirst=True, errors="coerce")
    d = d.dropna(subset=["t"]).sort_values("t")
    last = {}
    rest_h, rest_a = [], []
    for r in d.itertuples():
        rest_h.append((r.t - last[r.HomeTeam]).days if r.HomeTeam in last else np.nan)
        rest_a.append((r.t - last[r.AwayTeam]).days if r.AwayTeam in last else np.nan)
        last[r.HomeTeam] = last[r.AwayTeam] = r.t
    inv = 1 / d[["AvgH", "AvgD", "AvgA"]].to_numpy(float); p = inv / inv.sum(1, keepdims=True)
    io = 1 / d[["Avg>2.5", "Avg<2.5"]].to_numpy(float)
    rows.append(pd.DataFrame({"div": div, "sezon": s, "rh": rest_h, "ra": rest_a, "p_ev": p[:, 0], "y_ev": (d.FTHG > d.FTAG).astype(float).to_numpy(),
                              "p_ust": io[:, 0] / io.sum(1), "y_ust": ((d.FTHG + d.FTAG) > 2.5).astype(float).to_numpy()}))
D = pd.concat(rows).dropna()
D = D[(D.rh <= 21) & (D.ra <= 21)]  # milli ara / kış arası sonrası uç değerler dışarıda
D["fark"] = D.rh - D.ra
bins = [(-99, -3, "ev ≥3 gün daha az dinlenmiş"), (-2, -1, "ev 1–2 gün daha az"), (1, 2, "ev 1–2 gün daha fazla"), (3, 99, "ev ≥3 gün daha fazla")]
rng = np.random.default_rng(7)
res, pv = [], []
for tgt in ("ev", "ust"):
    for lo, hi, name in bins:
        g = D[(D.fark >= lo) & (D.fark <= hi)]
        r = (g["y_" + tgt] - g["p_" + tgt]).to_numpy()
        bs = np.array([r[rng.integers(0, len(r), len(r))].mean() for _ in range(2000)])
        se = r.std(ddof=1) / np.sqrt(len(r))
        from math import erf, sqrt
        z = r.mean() / se
        p = 2 * (1 - 0.5 * (1 + erf(abs(z) / sqrt(2))))
        pv.append(p)
        res.append({"hedef": "ev galibiyeti" if tgt == "ev" else "2,5 üst", "dilim": name, "maç": int(len(r)), "artık_ort(puan)": round(100 * r.mean(), 2),
                    "%90_aralık": [round(100 * np.quantile(bs, .05), 2), round(100 * np.quantile(bs, .95), 2)], "p": round(p, 4)})
order = np.argsort(pv); m = len(pv); q = np.empty(m); prev = 1.0
for rank, i in reversed(list(enumerate(order, 1))):
    prev = min(prev, pv[i] * m / rank); q[i] = prev
for r_, qq in zip(res, q):
    r_["BH_q"] = round(float(qq), 4)
    r_["sonuç"] = "anlamlı (piyasanın ötesinde etki)" if qq < 0.05 and abs(r_["artık_ort(puan)"]) >= 1 else ("istatistiksel olarak anlamlı ama pratik etki <1 puan" if qq < 0.05 else "ayırt edilemedi")
out = {"veri": f"{D['div'].nunique()} lig, sezonlar ≤2024/25, {len(D)} maç", "uyarı": "Dinlenme yalnızca lig maçlarından hesaplanır (kupa/Avrupa yok): vekil ölçüttür.",
       "sonuçlar": res,
       "karar": "Bütün dilimlerde etki ayırt edilemiyorsa ya da pratik etki <1 puansa, dinlenme farkı aktif modele EKLENMEZ."}
json.dump(out, open(os.path.join(ROOT, "research", "results", "rest_days_study.json"), "w"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
