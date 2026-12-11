"""v7 GELİŞTİRME (beş lig): ev avantajını daha hızlı izleyen Poisson bileşeni.

Kullanılan veri: 2017/18–2024/25. 2023/24 ve 2024/25 kilitli set D'ydi ve v6 kararı için
bir kez açıldı; burada yalnızca geliştirme verisi olarak kullanılıyor, hiçbir sürümün
yürürlüğe alınma kararı bu sonuçlara dayanmıyor. Karar mühürlü kilitli set E'de (2025/26)
ön kayıttan sonra verilecek. 2025/26 ve sonrası bu betikte hiç okunmaz.
"""
import json
import os
import sys
from dataclasses import replace

import pandas as pd

from multi import load_multi
from futbol_lab.evaluation import compare
from futbol_lab.model import rps
from futbol_lab.poisson import PoissonVersion
from futbol_lab.schema import outcome
from futbol_lab.versions import VERSIONS, EnsembleVersion, ModelVersion

HERE = os.path.dirname(os.path.abspath(__file__))
SEALED_FROM = "2025/2026"
EVAL = ["2021/2022", "2022/2023", "2023/2024", "2024/2025"]
df = load_multi()
dev = df[df["season"] < SEALED_FROM].copy()
assert not (dev["season"] >= SEALED_FROM).any()

base_cfg = VERSIONS["v5"].cfg
cands = {f"v7_hl{hl}": EnsembleVersion(f"v7_hl{hl}", ModelVersion("v1", ["elo_diff"]),
                                        PoissonVersion("p", replace(base_cfg, home_xi=0.6931 / hl)))
         for hl in [120, 240, 365]}
out = {"not": __doc__.strip().splitlines()[0], "sezonlar": {}}
for season in EVAL:
    va = dev[(dev["season"] == season) & (dev["match_status"] == "oynandı")]
    ids = va["match_id"].tolist()
    y = outcome(va["home_goals"], va["away_goals"])
    train = dev.loc[dev["season"] < season, "match_id"]
    sub = dev[dev["season"] <= season]
    wk = pd.to_datetime(va["kickoff"], utc=True).dt.strftime("%G-%V").to_numpy()
    probs = {}
    for name, v in [("v6", VERSIONS["v6"]), *cands.items()]:
        f = v.featurize(sub, ids)
        v.fit(f, train)
        probs[name] = v.predict(f, ids)
    res = {"maç": len(ids), "v6_rps": round(float(rps(probs["v6"], y).mean()), 5)}
    for name in cands:
        c = compare(rps(probs["v6"], y), rps(probs[name], y), 0.002, "RPS", blocks=wk)
        res[name] = {"fark": round(c.diff, 5), "aralık": [round(c.ci_low, 5), round(c.ci_high, 5)]}
    out["sezonlar"][season] = res
    print(season, json.dumps(res, ensure_ascii=False), flush=True)
json.dump(out, open(os.path.join(HERE, "results", "develop_v7_multi.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
