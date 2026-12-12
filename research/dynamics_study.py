"""Dinamik hipotezlerin GELİŞTİRME verisinde sınanması (mühürlü veri `devdata.development` ile dışlanır).

Yöntem: her özellik grubu için "v1 (güç farkı) + grup" lojistik modeli, yalnızca güç farkı
kullanan v1 ile aynı maçlarda karşılaştırılır. Sezon sezon ileriye doğru: test sezonu S için
model yalnızca S'den önceki geliştirme sezonlarıyla kurulur. Fark = yeni − v1 (negatif = iyi),
%90 aralık hafta bloklu bootstrap. Ayrıca koşullara göre (sezon başı/sonu, dengeli/dengesiz
maç, lig) aynı fark raporlanır. Bu bir keşif çalışmasıdır: sonuç yürürlükteki sürümü
değiştirmez; umut veren gruplar ancak ön kayıt + mühürlü setle sınanabilir.
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

from data import load
from devdata import assert_development, development
from futbol_lab.dynamics import GROUPS, build_dynamics
from futbol_lab.evaluation import compare
from futbol_lab.features import build_features
from futbol_lab.model import LogisticModel, log_loss, rps
from futbol_lab.schema import normalize, outcome

HERE = os.path.dirname(os.path.abspath(__file__))
DIVS = ["T1", "E0", "SP1", "I1", "D1", "F1"]
FIRST_TEST = "2019/2020"


def frame() -> pd.DataFrame:
    parts = []
    for div in DIVS:
        df = normalize(development(load(div)))
        f = build_features(df, use_odds="none").set_index("match_id")
        dyn = build_dynamics(df)
        parts.append(f.join(dyn))
    out = pd.concat(parts)
    assert_development(out.reset_index())
    return out[out["is_played"]].copy()


def ci(a, b, blocks):
    c = compare(a, b, 0.002, "RPS", blocks=blocks, n_boot=2000)
    return {"fark": round(c.diff, 5), "aralık": [round(c.ci_low, 5), round(c.ci_high, 5)]}


def main():
    data = frame()
    data["y"] = outcome(data["home_goals"], data["away_goals"])
    data["week"] = pd.to_datetime(data["kickoff"], utc=True).dt.strftime("%G-%V")
    seasons = sorted(data["season"].unique())
    tests = [s for s in seasons if s >= FIRST_TEST]
    preds = {}
    names = ["v1"] + list(GROUPS) + ["tümü"]
    for s in tests:
        tr, te = data[data["season"] < s], data[data["season"] == s]
        for name in names:
            feats = ["elo_diff"] + ([] if name == "v1" else sum(GROUPS.values(), []) if name == "tümü" else GROUPS[name])
            m = LogisticModel(feats, l2=1e-2).fit(tr)
            preds.setdefault(name, []).append(pd.DataFrame(m.predict_proba(te), index=te.index))
    P = {k: pd.concat(v).loc[data[data["season"] >= FIRST_TEST].index].to_numpy() for k, v in preds.items()}
    te = data[data["season"] >= FIRST_TEST]
    y = te["y"].to_numpy()
    base_r, base_l = rps(P["v1"], y), log_loss(P["v1"], y)
    cond = {
        "sezon_başı": te["early_season"].to_numpy() == 1,
        "sezon_sonu": te["late_season"].to_numpy() == 1,
        "dengeli_maç": np.abs(te["elo_diff"].to_numpy()) < 60,
        "favorili_maç": np.abs(te["elo_diff"].to_numpy()) >= 150,
        **{f"lig:{lg}": (te["league"] == lg).to_numpy() for lg in te["league"].unique()},
    }
    wk = te["week"].to_numpy()
    out = {"yöntem": __doc__.strip(), "test_maçı": int(len(te)), "test_sezonları": tests,
           "v1_rps": round(float(base_r.mean()), 5), "gruplar": {}}
    for name in names[1:]:
        r, ll = rps(P[name], y), log_loss(P[name], y)
        res = {"özellikler": ["elo_diff"] + (sum(GROUPS.values(), []) if name == "tümü" else GROUPS[name]),
               "rps": ci(base_r, r, wk), "log_loss": ci(base_l, ll, wk), "koşullar": {}}
        for cn, mask in cond.items():
            if mask.sum() >= 200:
                res["koşullar"][cn] = {"maç": int(mask.sum()), **ci(base_r[mask], r[mask], wk[mask])}
        out["gruplar"][name] = res
        print(f"{name:28s} {res['rps']}", flush=True)
    json.dump(out, open(os.path.join(HERE, "results", "dynamics_study.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
