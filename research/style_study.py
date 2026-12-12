"""Oyun karakteristikleri ve taktik eşleşme hipotezi — StatsBomb 2015/16, beş lig.

Takım stilleri sezonun İLK yarısındaki maçlardan çıkarılır (pas sayısı, ortalama pas uzunluğu,
uzun pas payı, pres yoğunluğu, ileri pres payı, çalım). Sezonun İKİNCİ yarısında, güç farkından
beklenen xG farkının açıklayamadığı kısım (artık) stil farkları ve stil etkileşimleriyle
açıklanabiliyor mu? Katsayılar maç bloklu bootstrap ile %90 aralıkla verilir. Keşif niteliğinde.
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

from statsbomb import load

HERE = os.path.dirname(os.path.abspath(__file__))
STYLE = ["pas", "pas_uzunluk_ort", "uzun_pas_payı", "pres", "ileri_pres_payı", "çalım"]


def main():
    D = load()
    M = D["match"].copy()
    M["date"] = pd.to_datetime(M["date"])
    cut = M["date"].quantile(0.5)
    st = D["style"].copy()
    s = pd.json_normalize(st["stats"].map(json.loads))
    st = pd.concat([st[["match_id", "team"]], s], axis=1).fillna(0)
    st["pas_uzunluk_ort"] = st["pas_uzunluk"] / st["pas"].clip(lower=1)
    st["uzun_pas_payı"] = st["uzun_pas"] / st["pas"].clip(lower=1)
    st["ileri_pres_payı"] = st["ileri_pres"] / st["pres"].clip(lower=1)
    st = st.merge(M[["match_id", "date"]], on="match_id")
    xg = D["shots"].groupby(["match_id", "team"])["xg"].sum()
    first = st[st["date"] <= cut]
    prof = first.groupby("team")[STYLE].mean()
    prof = (prof - prof.mean()) / prof.std()
    xf = {}
    for m in M[M["date"] <= cut].itertuples():
        for t, o in [(m.home, m.away), (m.away, m.home)]:
            xf.setdefault(t, []).append((xg.get((m.match_id, t), 0.0), xg.get((m.match_id, o), 0.0)))
    att = {t: np.mean([a for a, _ in v]) for t, v in xf.items()}
    dfn = {t: np.mean([b for _, b in v]) for t, v in xf.items()}
    rows = []
    for m in M[M["date"] > cut].itertuples():
        if m.home not in prof.index or m.away not in prof.index:
            continue
        exp = (att[m.home] + dfn[m.away]) / 2 - (att[m.away] + dfn[m.home]) / 2
        act = xg.get((m.match_id, m.home), 0.0) - xg.get((m.match_id, m.away), 0.0)
        ph, pa = prof.loc[m.home], prof.loc[m.away]
        row = {"match_id": m.match_id, "artık": act - exp, "beklenen": exp}
        for c in STYLE:
            row[f"fark:{c}"] = ph[c] - pa[c]
        # Önceden belirlenmiş birkaç etkileşim (keşif): ileri pres × rakibin kısa pas oyunu, uzun pas × rakibin ileri presi
        row["etkileşim:ev_ileri_pres×dep_pas"] = ph["ileri_pres_payı"] * pa["pas"] - pa["ileri_pres_payı"] * ph["pas"]
        row["etkileşim:ev_uzun_pas×dep_ileri_pres"] = ph["uzun_pas_payı"] * pa["ileri_pres_payı"] - pa["uzun_pas_payı"] * ph["ileri_pres_payı"]
        rows.append(row)
    R = pd.DataFrame(rows)
    cols = [c for c in R.columns if c.startswith(("fark:", "etkileşim:"))]
    X = np.column_stack([np.ones(len(R)), R[cols].to_numpy()])
    yv = R["artık"].to_numpy()
    beta = np.linalg.lstsq(X, yv, rcond=None)[0]
    rng = np.random.default_rng(0)
    boots = []
    for _ in range(1000):
        i = rng.integers(0, len(R), len(R))
        boots.append(np.linalg.lstsq(X[i], yv[i], rcond=None)[0])
    lo, hi = np.percentile(boots, [5, 95], axis=0)
    resid = yv - X @ beta
    # Dışarıda bırakılan doğrulama: ilk yarının artığını ikinci yarıda tahmin eden katsayılar değil,
    # ikinci yarı içinde 5 katlı çapraz doğrulama ile açıklanan varyans (R²_cv)
    folds = np.arange(len(R)) % 5
    pred = np.zeros(len(R))
    for f in range(5):
        b = np.linalg.lstsq(X[folds != f], yv[folds != f], rcond=None)[0]
        pred[folds == f] = X[folds == f] @ b
    r2cv = 1 - ((yv - pred) ** 2).sum() / ((yv - yv.mean()) ** 2).sum()
    out = {"not": __doc__.strip(), "maç": int(len(R)), "takım": int(len(prof)),
           "katsayılar(xG farkı artığı)": {c: {"değer": round(float(b), 3), "%90": [round(float(l), 3), round(float(h), 3)],
                                               "sıfırı_dışlıyor": bool(l > 0 or h < 0)}
                                           for c, b, l, h in zip(["sabit"] + cols, beta, lo, hi)},
           "R2_çapraz_doğrulama": round(float(r2cv), 4),
           "R2_eğitim": round(float(1 - (resid ** 2).sum() / ((yv - yv.mean()) ** 2).sum()), 4),
           "stil_profilleri(ilk_yarı, standart)": {t: {c: round(float(v), 2) for c, v in row.items()} for t, row in prof.iterrows()}}
    json.dump(out, open(os.path.join(HERE, "results", "style_study.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: out[k] for k in ["maç", "katsayılar(xG farkı artığı)", "R2_çapraz_doğrulama", "R2_eğitim"]}, ensure_ascii=False, indent=0))


if __name__ == "__main__":
    main()
