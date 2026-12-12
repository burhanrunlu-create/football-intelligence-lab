"""Veri güncelliği: StatsBomb 2015/16 (beş lig) ile ilişkiler güncel açık verilerde (2018+) geçerli mi?

Güncel set temsilî DEĞİLDİR: çoğu turnuva (Dünya Kupası, Euro, Copa, AFCON) ve tek takım odaklı lig maçları
(Barcelona, Leverkusen, PSG). Bu yüzden farklar "dönem" kadar "maç türü" farkını da içerir. Lig maçları için
dönem karşılaştırması ayrıca football-data devre skorlarıyla 2017/18–2024/25 arasında yapılır."""
import json
import os

import numpy as np
import pandas as pd

from sb_common import prep, state_at
from statsbomb import load
from data import load as fd_load
from devdata import development
from futbol_lab.inplay import LiveModel, segments
from futbol_lab.model import rps
from futbol_lab.evaluation import compare

HERE = os.path.dirname(os.path.abspath(__file__))


def stats(P, D):
    g = D["goals"]
    M = P["M"]
    bins = pd.cut(g["minute"], [0, 15, 30, 45, 60, 75, 90, 200], right=False, labels=["0-15", "15-30", "30-45", "45-60", "60-75", "75-90", "90+"])
    reds_m = sum(len(r["reds"]) > 0 for r in P["recs"])
    subs = D["subs"].groupby("match_id").size()
    return {"maç": int(len(M)), "maç_başı_gol": round(len(g) / len(M), 3), "gol/xG": round(len(g) / D["shots"]["xg"].sum(), 3),
            "ilk_yarı_gol_payı": round(float((g["period"] == 1).mean()), 3),
            "gol_zamanlaması": {str(k): round(float(v), 3) for k, v in bins.value_counts(normalize=True).sort_index().items()},
            "kırmızı_kartlı_maç_payı": round(reds_m / len(M), 3), "maç_başı_değişiklik": round(float(subs.mean()), 2),
            "ortalama_bitiş_dakikası": round(float(M["end_minute"].mean()), 1),
            "beraberlik_oranı": round(float(np.mean([r["y"] == 1 for r in P["recs"]])), 3),
            "ev_galibiyeti": round(float(np.mean([r["y"] == 0 for r in P["recs"]])), 3)}


def replay(model, recs, minutes=(15, 30, 45, 60, 75, 85)):
    out = {}
    y = np.array([r["y"] for r in recs])
    for t in minutes:
        p = np.array([model.predict(r["lam_h"], r["lam_a"], t, *state_at(r, t)) for r in recs])
        out[t] = rps(p, y)
    return out


def main():
    A, B = load("2015"), load("güncel")
    PA, PB = prep(A), prep(B)
    out = {"not": __doc__.strip(), "2015/16_beş_lig": stats(PA, A), "güncel_açık_veri": stats(PB, B)}
    # Güncel setin türlerine göre ayrı özet
    B_lg = PB["M"]["league"].str.contains("Liga|Ligue|Bundesliga|League|MLS|Super", regex=True)
    out["güncel_lig_maçı_sayısı"], out["güncel_turnuva_maçı_sayısı"] = int(B_lg.sum()), int((~B_lg).sum())
    # Canlı model aktarımı: 2015/16'da öğrenilen çarpanlar güncel maçlarda
    m15 = LiveModel().fit(PA["recs"])
    recsB = PB["recs"]
    cut = sorted(r["date"] for r in recsB)[len(recsB) // 2]
    trB, teB = [r for r in recsB if r["date"] <= cut], [r for r in recsB if r["date"] > cut]
    mB = LiveModel().fit(trB)
    naive = LiveModel(use_state=False, use_red=False, uniform_time=True)
    r15, rB, rN = replay(m15, teB), replay(mB, teB), replay(naive, teB)
    out["canlı_model_aktarımı"] = {"test_maçı(güncel, ikinci yarı)": len(teB), "eğitim_güncel_ilk_yarı": len(trB),
        "dakika": {str(t): {"2015_modeli": round(float(r15[t].mean()), 4), "güncel_ile_eğitilen": round(float(rB[t].mean()), 4),
                            "sade": round(float(rN[t].mean()), 4),
                            "2015_modeli_eksi_sade": (lambda c: {"fark": round(c.diff, 4), "aralık": [round(c.ci_low, 4), round(c.ci_high, 4)]})(compare(rN[t], r15[t], 0.002, n_boot=2000))}
                   for t in r15},
        "çarpanlar_2015": m15.to_dict() | {"yoğunluk": None}, "çarpanlar_güncel": mB.to_dict() | {"yoğunluk": None}}
    # Lig maçlarında dönem karşılaştırması: football-data devre skorları (geliştirme verisi)
    per = []
    for div in ["E0", "SP1", "I1", "D1", "F1", "T1"]:
        df = development(load_fd(div))
        df = df[df["match_status"] == "oynandı"]
        for se, g in df.groupby("season"):
            tot = g["home_goals"].sum() + g["away_goals"].sum()
            per.append({"lig": div, "sezon": se, "maç_başı_gol": round(tot / len(g), 3),
                        "ilk_yarı_gol_payı": round(float((g["ht_home_goals"].sum() + g["ht_away_goals"].sum()) / tot), 3),
                        "ev_galibiyeti": round(float((g["home_goals"] > g["away_goals"]).mean()), 3),
                        "beraberlik": round(float((g["home_goals"] == g["away_goals"]).mean()), 3),
                        "kırmızı_kart_maç_payı": round(float(((g["home_red"] + g["away_red"]) > 0).mean()), 3)})
    P = pd.DataFrame(per)
    out["lig_dönemleri(football-data)"] = P.groupby("sezon")[["maç_başı_gol", "ilk_yarı_gol_payı", "ev_galibiyeti", "beraberlik", "kırmızı_kart_maç_payı"]].mean().round(3).to_dict("index")
    json.dump(out, open(os.path.join(HERE, "results", "era_study.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: out[k] for k in ["2015/16_beş_lig", "güncel_açık_veri"]}, ensure_ascii=False))
    print(json.dumps(out["canlı_model_aktarımı"]["dakika"], ensure_ascii=False))
    print(json.dumps(out["lig_dönemleri(football-data)"], ensure_ascii=False))


def load_fd(div):
    from futbol_lab.schema import normalize
    return normalize(fd_load(div))


if __name__ == "__main__":
    main()
