"""Beş lig GELİŞTİRME karşılaştırması (yalnızca 2017/18–2022/23). Yeni ayar YAPILMAZ:
v1 ve v4 Süper Lig'de sabitlenen tanımlarıyla kullanılır. Amaç betimlemek ve
ön kayıt için beklenen güç düzeyini görmek."""
import json
import os

import numpy as np

from multi import load_multi
from futbol_lab.evaluation import compare
from futbol_lab.model import rps
from futbol_lab.schema import outcome
from futbol_lab.versions import VERSIONS, market_probs

HERE = os.path.dirname(os.path.abspath(__file__))
SEALED_FROM = "2023/2024"
df = load_multi()
dev = df[df["season"] < SEALED_FROM].copy()
train = dev.loc[dev["season"] < "2022/2023", "match_id"]
va = dev[(dev["season"] == "2022/2023") & (dev["match_status"] == "oynandı")]
ids = va["match_id"].tolist()
y = outcome(va["home_goals"], va["away_goals"])
out = {"doğrulama_maçı": len(ids)}
probs = {}
for name in ["v1", "v2", "v4"]:
    v = VERSIONS[name]
    f = v.featurize(dev, ids) if name == "v4" else v.featurize(dev)
    v.fit(f, train)
    probs[name] = v.predict(f, ids)
    out[f"{name}_rps"] = round(float(rps(probs[name], y).mean()), 5)
ok = va[["odds_home", "odds_draw", "odds_away"]].notna().all(axis=1).to_numpy()
out["piyasa_rps"] = round(float(rps(market_probs(va[ok], ("odds_home", "odds_draw", "odds_away")), y[ok]).mean()), 5)
weeks = va["kickoff"].str.slice(0, 10).map(lambda s: s).to_numpy()
import pandas as pd  # noqa: E402
wk = pd.to_datetime(va["kickoff"], utc=True).dt.strftime("%G-%V").to_numpy()
for name in ["v2", "v4"]:
    c = compare(rps(probs["v1"], y), rps(probs[name], y), 0.002, "RPS", blocks=wk)
    out[f"{name}_eksi_v1"] = {"fark": round(c.diff, 5), "aralık": [round(c.ci_low, 5), round(c.ci_high, 5)], "karar": c.verdict}
json.dump(out, open(os.path.join(HERE, "results", "develop_multi.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
