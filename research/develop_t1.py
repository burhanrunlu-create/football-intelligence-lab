"""GELİŞTİRME aşaması: yalnızca eğitim (2017/18-2021/22) ve doğrulama (2022/23) sezonları.

Kilitli setler (2023/24 ve sonrası) burada HİÇ kullanılmaz; betik bunu denetler.
Doğrulama sezonu tekrar tekrar kullanılabilir; bu yüzden buradaki en iyi sonuç
iyimser yanlıdır ve kesin değerlendirme kilitli sette yapılır.
"""
import itertools
import json
import os
import sys

import numpy as np

from data import load  # noqa: E402  (research/ içinden çalıştırılır)
from futbol_lab.features import FEATURES_BASE, EloConfig
from futbol_lab.model import rps
from futbol_lab.schema import outcome
from futbol_lab.versions import ModelVersion

TRAIN = ["2017/2018", "2018/2019", "2019/2020", "2020/2021", "2021/2022"]
VALID = ["2022/2023"]
SEALED_FROM = "2023/2024"

df = load()
dev = df[df["season"] < SEALED_FROM].copy()  # kilitli sezonlar geliştirme verisinden tamamen çıkarılır
assert dev["season"].max() < SEALED_FROM

grid = list(itertools.product([15, 20, 30], [40, 60, 80], [1.0, 0.8, 0.6], ["sabit", "düşenlerin_ortalaması"]))
res = []
cache = {}
for k, home, carry, prom in grid:
    cfg = EloConfig(k=k, home=home, season_carry=carry, promoted_start=prom)
    for feats_name, feats_list in [("elo", ["elo_diff"]), ("elo+form", FEATURES_BASE)]:
        v = ModelVersion("dev", feats_list, cfg)
        key = cfg
        if key not in cache:
            cache[key] = v.featurize(dev)
        f = cache[key]
        tr = f.index[f["season"].isin(TRAIN)]
        va = f.index[f["season"].isin(VALID) & f["is_played"]]
        v.fit(f, tr)
        y = outcome(f.loc[va, "home_goals"], f.loc[va, "away_goals"])
        res.append({**cfg.to_dict(), "girdiler": feats_name, "doğrulama_rps": float(rps(v.predict(f, va), y).mean()), "n": len(va)})

res.sort(key=lambda r: r["doğrulama_rps"])
ref = [r for r in res if r["k"] == 20 and r["home"] == 60 and r["season_carry"] == 1.0 and r["promoted_start"] == "sabit"]
out = {"en_iyi_10": res[:10], "varsayılan_ayar": ref, "denenen_ayar": len(res)}
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "develop_t1.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
