"""Gerçek veride anomali dedektörü ölçümü (yalnızca kilitli olmayan sezonlar: 2017/18-2022/23).

Not: "temiz" sayılan satırlar gerçek veri olduğu için kendi içlerinde fark edilmemiş hatalar
barındırabilir; yanlış alarm oranı bu nedenle üst sınır gibi okunmalıdır.
"""
import json
import os

import pandas as pd

from data import load
from futbol_lab import pipeline
from futbol_lab.anomaly import score_anomalies
from futbol_lab.features import build_features
from futbol_lab.schema import normalize

HERE = os.path.dirname(os.path.abspath(__file__))
df = load()
dev = df[(df.season < "2023/2024") & (df.match_status == "oynandı")].reset_index(drop=True)
# Tohum 2: dedektör sezon içi ölçeklemeye geçirildikten sonra seçildi. Tohum 1 sonuçları
# (küresel ölçek) düzeltme sırasında görüldüğü için bağımsız ölçüm sayılmaz.
res = pipeline.anomaly_experiment(dev, rate=0.03, seed=2, max_false_alarm=0.01)
res["not"] = ("Sezon içi ölçekleme, tüm sezonlarla çalıştırılan denemede 2025/26 marj kaymasının %16 yanlış "
              "alarm üretmesi üzerine eklendi. Önceki küresel ölçekli sürüm (tohum 1, geliştirme sezonları): "
              "yakalama 0.846, yanlış alarm 0.001.")

f = build_features(normalize(dev), use_odds="none")
sc = score_anomalies(f)
top = pd.concat([f[["match_id", "kickoff", "home_goals", "away_goals", "odds_home", "odds_draw", "odds_away", "elo_diff", "history_home", "history_away"]], sc], axis=1)
top = top[top["puan"] >= res["seçilen_eşik"]].sort_values("puan", ascending=False)
res["ham_veride_işaretlenen"] = top.astype({"kickoff": str}).round(3).to_dict("records")
json.dump(res, open(os.path.join(HERE, "results", "anomaly_t1.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in res.items() if k not in ("eşik_tablosu_bağımsız_yarı", "ham_veride_işaretlenen")}, ensure_ascii=False, indent=1))
print(len(top), "ham satır işaretlendi")
