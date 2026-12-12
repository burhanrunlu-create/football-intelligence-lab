"""Aday hipotez (model teşhisinden): Bundesliga'da beraberlik kaçırma yoğunlaşması → lige özgü
taban sonuç dağılımı (lig sabit terimleri) v1s'yi iyileştirir mi? GELİŞTİRME verisi, ileriye doğru."""
import json
import os

import numpy as np
import pandas as pd

from dynamics_study import frame, ci
from futbol_lab.model import LogisticModel, rps
from futbol_lab.schema import outcome

HERE = os.path.dirname(os.path.abspath(__file__))
V1S = ["elo_diff", "sot_share_diff", "finish_luck_diff"]
data = frame()
data["y"] = outcome(data["home_goals"], data["away_goals"])
data["week"] = pd.to_datetime(data["kickoff"], utc=True).dt.strftime("%G-%V")
leagues = sorted(data["league"].unique())
for lg in leagues[1:]:
    data[f"lig:{lg}"] = (data["league"] == lg).astype(float)
dummies = [f"lig:{lg}" for lg in leagues[1:]]
te = data[data["season"] >= "2021/2022"]
P = {"v1s": [], "v1s+lig": []}
for s in sorted(te["season"].unique()):
    tr, ts = data[data["season"] < s], data[data["season"] == s]
    P["v1s"].append(LogisticModel(V1S).fit(tr).predict_proba(ts))
    P["v1s+lig"].append(LogisticModel(V1S + dummies).fit(tr).predict_proba(ts))
y, wk = te["y"].to_numpy(), te["week"].to_numpy()
a, b = rps(np.vstack(P["v1s"]), y), rps(np.vstack(P["v1s+lig"]), y)
out = {"genel": ci(a, b, wk), "lig": {lg: ci(a[(te.league == lg).to_numpy()], b[(te.league == lg).to_numpy()], wk[(te.league == lg).to_numpy()]) for lg in leagues},
       "beraberlik_oranı_lig": {lg: round(float((te[te.league == lg].y == 1).mean()), 3) for lg in leagues},
       "not": __doc__.strip()}
json.dump(out, open(os.path.join(HERE, "results", "league_base_study.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False))
