"""B4 — Toplam gol olasılıklarının kalibrasyonu (GELİŞTİRME verisi, 21 lig).

Gözlem (selection_validation): v5 λ'larından türetilen toplam gol olasılıkları fazla uçta (ör. %74 dendiğinde %68).
Aday: λ_ev, λ_dep aynı oranla, toplam beklentiyi lig ortalamasına doğru w kadar çeken bir büzülmeyle düzeltilir:
    λ_top' = w·λ_top + (1−w)·L,  L = önceki sezonun lig maç başı golü;  oran λ_ev/λ_dep korunur.
w YALNIZCA 2022/23 sezonunda seçilir (ızgara), 2023/24–2024/25'te bağımsız olarak sınanır.
Bir tür ancak bağımsız sezonlarda taban (lig sıklığı) karşısında anlamlı iyi ve ECE ≤ 0.03 olursa doğrulanmış sayılır."""
import json
import os

import numpy as np
import pandas as pd

from data import load
from devdata import development
from futbol_lab.evaluation import compare
from futbol_lab.markets import joint
from futbol_lab.schema import normalize
from futbol_lab.versions import VERSIONS
from selection_validation import DIVS, ece

HERE = os.path.dirname(os.path.abspath(__file__))
FIT, TESTS = "2022/2023", ["2023/2024", "2024/2025"]
GRID = [1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3]


def rows():
    out = []
    for div in DIVS:
        df = normalize(development(load(div)))
        pl = df[df["match_status"] == "oynandı"].sort_values("kickoff")
        for s in [FIT] + TESTS:
            te = pl[pl["season"] == s]
            prev = pl[pl["season"] < s]
            if not len(te) or len(prev) < 500:
                continue
            L = float((prev[prev["season"] == prev["season"].iloc[-1]][["home_goals", "away_goals"]].sum(1)).mean())
            ff = float((prev["ht_home_goals"].sum() + prev["ht_away_goals"].sum()) / (prev["home_goals"].sum() + prev["away_goals"].sum()))
            f5 = VERSIONS["v5"].featurize(df, te["match_id"].tolist())
            for r in te.itertuples():
                lh, la = f5.at[r.match_id, "lambda_home"], f5.at[r.match_id, "lambda_away"]
                if np.isfinite(lh) and np.isfinite(la) and pd.notna(r.ht_home_goals):
                    out.append((div, s, r.kickoff.strftime("%G-%V"), lh, la, L, ff, int(r.home_goals), int(r.away_goals), int(r.ht_home_goals), int(r.ht_away_goals)))
        print(div, len(out), flush=True)
    return pd.DataFrame(out, columns=["lig", "sezon", "hafta", "lh", "la", "L", "ff", "hg", "ag", "h1", "a1"])


def probs(R, w):
    P = {k: [] for k in ["0,5 Üst", "1,5 Üst", "2,5 Üst", "3,5 Üst", "4,5 Üst", "KG Var", "İY 0,5 Üst", "İY 1,5 Üst", "2Y 0,5 Üst", "2Y 1,5 Üst"]}
    for r in R.itertuples():
        tot = r.lh + r.la
        k = (w * tot + (1 - w) * r.L) / tot
        j = joint(r.lh * k, r.la * k, r.ff)
        for n in range(5):
            P[f"{n},5 Üst"].append(j["üst"][f"{n}.5"])
        P["KG Var"].append(j["karşılıklı_gol"])
        h1 = j["ilk_yarı_skor"]; ii, jj = np.indices(h1.shape); t1 = np.bincount((ii + jj).ravel(), weights=h1.ravel())
        P["İY 0,5 Üst"].append(t1[1:].sum()); P["İY 1,5 Üst"].append(t1[2:].sum())
        l2 = (r.lh + r.la) * k * (1 - r.ff)
        P["2Y 0,5 Üst"].append(1 - np.exp(-l2)); P["2Y 1,5 Üst"].append(1 - np.exp(-l2) * (1 + l2))
    return {k: np.array(v) for k, v in P.items()}


def outcomes(R):
    t, t2 = R.hg + R.ag, (R.hg - R.h1) + (R.ag - R.a1)
    y = {f"{n},5 Üst": (t > n).to_numpy(int) for n in range(5)}
    y["KG Var"] = ((R.hg > 0) & (R.ag > 0)).to_numpy(int)
    y["İY 0,5 Üst"], y["İY 1,5 Üst"] = ((R.h1 + R.a1) > 0).to_numpy(int), ((R.h1 + R.a1) > 1).to_numpy(int)
    y["2Y 0,5 Üst"], y["2Y 1,5 Üst"] = (t2 > 0).to_numpy(int), (t2 > 1).to_numpy(int)
    return y


def ll(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def main():
    R = rows()
    fit, test = R[R.sezon == FIT].reset_index(drop=True), R[R.sezon.isin(TESTS)].reset_index(drop=True)
    yf, yt = outcomes(fit), outcomes(test)
    # w seçimi: 2022/23'te tüm türlerin ortalama log-loss'u
    score = {w: float(np.mean([ll(p, yf[k]).mean() for k, p in probs(fit, w).items()])) for w in GRID}
    w = min(score, key=score.get)
    P0, Pw = probs(test, 1.0), probs(test, w)
    out = {"not": __doc__.strip(), "seçilen_w(2022/23)": w, "ızgara": score, "test_maçı": int(len(test)), "türler": {}}
    blocks = (test.lig + test.hafta).to_numpy()
    for k in P0:
        y = yt[k]
        base = test.assign(y=y).groupby("lig")["y"].transform("mean").to_numpy()
        c0 = compare(ll(base, y), ll(Pw[k], y), 0.0, "log-loss", blocks=blocks, n_boot=1000)
        c1 = compare(ll(P0[k], y), ll(Pw[k], y), 0.0, "log-loss", blocks=blocks, n_boot=1000)
        e = ece(Pw[k], y)
        lig_e = {lg: round(ece(Pw[k][(test.lig == lg).to_numpy()], y[(test.lig == lg).to_numpy()]), 3) for lg in test.lig.unique()}
        out["türler"][k] = {"eski_ECE": round(ece(P0[k], y), 4), "yeni_ECE": round(e, 4), "yeni_eksi_taban": {"fark": round(c0.diff, 4), "aralık": [round(c0.ci_low, 4), round(c0.ci_high, 4)]},
                            "yeni_eksi_eski": {"fark": round(c1.diff, 4), "aralık": [round(c1.ci_low, 4), round(c1.ci_high, 4)]},
                            "durum": "doğrulandı" if c0.ci_high < 0 and e <= 0.03 else "doğrulanmadı", "lig_ECE": lig_e}
    json.dump(out, open(os.path.join(HERE, "results", "goal_calibration_study.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(w, json.dumps({k: (v["durum"], v["yeni_eksi_taban"]["fark"], v["yeni_eksi_taban"]["aralık"], v["eski_ECE"], v["yeni_ECE"]) for k, v in out["türler"].items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
