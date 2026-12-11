"""v4 GELİŞTİRME: gol sayısına dayalı model, yalnızca 2017/18–2022/23 verisiyle.

v3 deneyiminden ders: çok sayıda ayar denemek doğrulama sonucunu iyimser yapar.
Bu yüzden ızgara bilinçli olarak küçük tutuldu (12 ayar) ve seçim kuralı önceden
belirlendi: doğrulama RPS'i en düşük olan ayar seçilir.
"""
import itertools
import json
import os

from data import load
from futbol_lab.model import rps
from futbol_lab.poisson import PoissonConfig, predict_point_in_time
from futbol_lab.schema import outcome

HERE = os.path.dirname(os.path.abspath(__file__))
SEALED_FROM = "2023/2024"
df = load()
dev = df[df["season"] < SEALED_FROM].copy()
assert dev["season"].max() < SEALED_FROM
va = dev[(dev["season"] == "2022/2023") & (dev["match_status"] == "oynandı")]
y = outcome(va["home_goals"], va["away_goals"])

res = []
for xi, l2, rho in itertools.product([0.0015, 0.003, 0.006], [2.0, 10.0], [0.0, -0.08]):
    cfg = PoissonConfig(xi=xi, l2=l2, rho=rho)
    p = predict_point_in_time(dev, cfg, va["match_id"]).loc[va["match_id"], ["p_home", "p_draw", "p_away"]].to_numpy()
    res.append({**cfg.to_dict(), "doğrulama_rps": round(float(rps(p, y).mean()), 5), "n": len(va)})
res.sort(key=lambda r: r["doğrulama_rps"])
out = {"sonuçlar": res, "seçilen": res[0], "karşılaştırma_v1_doğrulama_rps": 0.20840, "piyasa_doğrulama_rps": 0.20002}
json.dump(out, open(os.path.join(HERE, "results", "develop_v4_t1.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for r in res:
    print(r)
