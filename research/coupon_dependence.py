"""Kupon ayakları arasındaki bağımlılık: aynı gün aynı ligdeki maçların sonuçları birbirine bağlı mı?
Yalnızca geliştirme sezonları (≤ 2024/25; mühürlü ve onay setleri dışlanır). Tahmin = piyasa ortalaması (marj arındırılmış),
artık = gerçekleşen − olasılık. Aynı gün aynı lig maç çiftlerinde artıkların korelasyonu ölçülür; farklı lig çiftleri kontrol grubudur.
Sonuç `results/coupon_dependence.json` → kupon birleşik olasılığı bu ölçülen ρ ile düzeltilir."""
import glob, json, os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEV_SEASONS = {"1718", "1819", "1920", "2021", "2122", "2223", "2324", "2425"}
rows = []
for f in sorted(glob.glob(os.path.join(ROOT, "data", "raw", "*_*.csv"))):
    div, s = os.path.basename(f)[:-4].rsplit("_", 1)
    if s not in DEV_SEASONS:
        continue
    d = pd.read_csv(f, encoding="latin1", on_bad_lines="skip")
    need = ["Date", "FTHG", "FTAG", "AvgH", "AvgD", "AvgA", "Avg>2.5", "Avg<2.5"]
    if not set(need) <= set(d.columns):
        continue
    d = d.dropna(subset=need)
    inv = 1 / d[["AvgH", "AvgD", "AvgA"]].to_numpy(float); p = inv / inv.sum(1, keepdims=True)
    io = 1 / d[["Avg>2.5", "Avg<2.5"]].to_numpy(float); po = io[:, 0] / io.sum(1)
    hg, ag = d.FTHG.to_numpy(int), d.FTAG.to_numpy(int)
    fav = p[:, [0, 2]].argmax(1)  # favori tarafın kazanması (kuponlarda tipik ayak)
    pf = np.where(fav == 0, p[:, 0], p[:, 2]); yf = np.where(fav == 0, hg > ag, ag > hg).astype(float)
    rows.append(pd.DataFrame({"div": div, "sezon": s, "tarih": pd.to_datetime(d.Date, dayfirst=True, errors="coerce").dt.date,
                              "r_fav": yf - pf, "v_fav": pf * (1 - pf), "r_ust": (hg + ag > 2.5) - po, "v_ust": po * (1 - po)}))
D = pd.concat(rows).dropna(subset=["tarih"])


def pair_corr(df, col, same_league: bool, rng, max_pairs=200000):
    """Çiftlerde standartlaştırılmış artıkların çarpımının ortalaması ≈ korelasyon; bootstrap (gün bazında) %90 aralık."""
    z = (df[col] / np.sqrt(df["v_" + col[2:]])).to_numpy()
    days = df["tarih"].to_numpy(); divs = df["div"].to_numpy()
    prods, groups = [], []
    for day, idx in pd.Series(range(len(df))).groupby(days):
        ii = idx.to_numpy()
        for a in range(len(ii)):
            for b in range(a + 1, len(ii)):
                if (divs[ii[a]] == divs[ii[b]]) == same_league:
                    prods.append(z[ii[a]] * z[ii[b]]); groups.append(day)
    prods, groups = np.array(prods), np.array(groups)
    est = float(prods.mean())
    ug = np.unique(groups); gi = {g: i for i, g in enumerate(ug)}; gidx = np.array([gi[g] for g in groups])
    sums, cnts = np.bincount(gidx, prods), np.bincount(gidx)
    bs = []
    for _ in range(400):
        w = np.bincount(rng.integers(0, len(ug), len(ug)), minlength=len(ug))
        bs.append(float((w * sums).sum() / (w * cnts).sum()))
    return {"ρ": round(est, 4), "%90_aralık": [round(float(np.quantile(bs, .05)), 4), round(float(np.quantile(bs, .95)), 4)], "çift": int(len(prods))}


rng = np.random.default_rng(20261212)
out = {"veri": f"{D['div'].nunique()} lig, sezonlar ≤2024/25, {len(D)} maç (geliştirme verisi)",
       "favori_kazanır": {"aynı_gün_aynı_lig": pair_corr(D, "r_fav", True, rng), "aynı_gün_farklı_lig": pair_corr(D, "r_fav", False, rng)},
       "2,5_üst": {"aynı_gün_aynı_lig": pair_corr(D, "r_ust", True, rng), "aynı_gün_farklı_lig": pair_corr(D, "r_ust", False, rng)}}
json.dump(out, open(os.path.join(ROOT, "research", "results", "coupon_dependence.json"), "w"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
