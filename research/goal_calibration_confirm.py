"""Ön kayıtlı onay testi (preregistration_goal_calibration.md): v5g, 15 lig, 2025/26. Bir kez çalıştırılır."""
import json
import os
import subprocess

import numpy as np
import pandas as pd

from data import load
from devdata import development
from futbol_lab.evaluation import compare
from futbol_lab.schema import normalize
from futbol_lab.versions import VERSIONS
from goal_calibration_study import ll, outcomes, probs
from selection_validation import ece

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results", "goal_calibration_confirm.json")
DIVS = ["E2", "E3", "SC0", "SC1", "SC2", "SC3", "B1", "N1", "P1", "G1", "E1", "SP2", "I2", "D2", "F2"]
SEASON, W = "2025/2026", 0.5


def main():
    assert not os.path.exists(OUT), "Onay seti zaten açıldı; tekrar kullanılmaz."
    pre = "research/preregistration_goal_calibration.md"
    assert subprocess.run(["git", "log", "origin/claude/zealous-cori-5okand", "--oneline", "--", pre], capture_output=True, text=True, cwd=os.path.dirname(HERE)).stdout.strip(), "Ön kayıt gönderilmemiş"
    rows, base_freq = [], {}
    for div in DIVS:
        df = normalize(development(load(div)))
        pl = df[df["match_status"] == "oynandı"].sort_values("kickoff")
        te, prev = pl[pl["season"] == SEASON], pl[pl["season"] < SEASON]
        if not len(te):
            continue
        last = prev[prev["season"] == prev["season"].iloc[-1]]
        L = float((last["home_goals"] + last["away_goals"]).mean())
        ff = float((prev["ht_home_goals"].sum() + prev["ht_away_goals"].sum()) / (prev["home_goals"].sum() + prev["away_goals"].sum()))
        lr = last.assign(lh=0, la=0, hg=last.home_goals.astype(int), ag=last.away_goals.astype(int),
                         h1=last.ht_home_goals.fillna(0).astype(int), a1=last.ht_away_goals.fillna(0).astype(int))
        base_freq[div] = {k: float(v.mean()) for k, v in outcomes(lr[["hg", "ag", "h1", "a1"]]).items()}
        f5 = VERSIONS["v5"].featurize(df, te["match_id"].tolist())
        for r in te.itertuples():
            lh, la = f5.at[r.match_id, "lambda_home"], f5.at[r.match_id, "lambda_away"]
            if np.isfinite(lh) and np.isfinite(la) and pd.notna(r.ht_home_goals):
                rows.append((div, r.kickoff.strftime("%G-%V"), lh, la, L, ff, int(r.home_goals), int(r.away_goals), int(r.ht_home_goals), int(r.ht_away_goals)))
        print(div, len(rows), flush=True)
    R = pd.DataFrame(rows, columns=["lig", "hafta", "lh", "la", "L", "ff", "hg", "ag", "h1", "a1"])
    P, Y = probs(R, W), outcomes(R)
    out = {"ön_kayıt": "research/preregistration_goal_calibration.md", "maç": int(len(R)), "w": W, "türler": {}}
    blocks = (R.lig + R.hafta).to_numpy()
    for k, p in P.items():
        y = Y[k]
        base = R["lig"].map(lambda d: base_freq[d][k]).to_numpy()
        c = compare(ll(base, y), ll(p, y), 0.0, "log-loss", blocks=blocks, n_boot=2000)
        e = ece(p, y)
        out["türler"][k] = {"fark(model−taban)": round(c.diff, 4), "aralık": [round(c.ci_low, 4), round(c.ci_high, 4)], "ECE": round(e, 4),
                            "durum": "doğrulandı" if c.ci_high < 0 and e <= 0.03 else "doğrulanmadı"}
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: (v["durum"], v["fark(model−taban)"], v["aralık"], v["ECE"]) for k, v in out["türler"].items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
