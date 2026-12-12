"""Senaryo motoru: maçın önemi (şampiyonluk/Avrupa/düşme olasılığına etkisi) tahmine katkı sağlar mı?
GELİŞTİRME verisi (mühürlü dışlanır). Her hafta başında, o ana kadarki puanlar ve Elo ile sezonun kalanı
400 kez simüle edilir; o haftanın maçları için önem değişkenleri hesaplanır. Sonra dynamics_study ile aynı
ileriye doğru protokolle v1s'ye eklenerek sınanır."""
import json
import os

import numpy as np
import pandas as pd

from dynamics_study import frame, ci
from futbol_lab.dynamics import EUROPE, RELEGATED
from futbol_lab.model import LogisticModel, rps
from futbol_lab.scenario import match_probs, match_stakes, simulate
from futbol_lab.schema import outcome

HERE = os.path.dirname(os.path.abspath(__file__))
V1S = ["elo_diff", "sot_share_diff", "finish_luck_diff"]


def stakes_for(data: pd.DataFrame) -> pd.DataFrame:
    rows = {}
    for (lg, se), g in data.groupby(["league", "season"]):
        g = g.sort_values("kickoff")
        week = pd.to_datetime(g["kickoff"], utc=True).dt.strftime("%G-%V")
        teams = set(g["home_team"]) | set(g["away_team"])
        for wk in week.unique():
            cur = g[week == wk]
            start = cur["kickoff"].min()
            past = g[(g["kickoff"] < start) & g["is_played"]]
            pts = {t: 0 for t in teams}
            for r in past.itertuples():
                pts[r.home_team] += 3 if r.home_goals > r.away_goals else 1 if r.home_goals == r.away_goals else 0
                pts[r.away_team] += 3 if r.away_goals > r.home_goals else 1 if r.home_goals == r.away_goals else 0
            rem = g[g["kickoff"] >= start]
            # O anki Elo: her takımın son maçındaki (bu haftadan önce) değeri
            elo = {}
            for r in g[g["kickoff"] < start].itertuples():
                elo[r.home_team], elo[r.away_team] = r.elo_home, r.elo_away
            eh = rem["home_team"].map(lambda t: elo.get(t, 1500.0)).to_numpy()
            ea = rem["away_team"].map(lambda t: elo.get(t, 1500.0)).to_numpy()
            fx = list(zip(rem["home_team"], rem["away_team"]))
            tm, P, res = simulate(pts, fx, match_probs(eh, ea), n=400, seed=hash((lg, se, wk)) % 2**32)
            targets = [k for k, mid in enumerate(rem.index) if mid in set(cur.index)]
            st = match_stakes(tm, P, res, fx, targets, EUROPE.get(lg, 6), RELEGATED.get(lg, 3))
            for k, v in st.items():
                rows[rem.index[k]] = v
    return pd.DataFrame.from_dict(rows, orient="index")


def main():
    data = frame()
    st = stakes_for(data)
    data = data.join(st)
    data["y"] = outcome(data["home_goals"], data["away_goals"])
    data["week"] = pd.to_datetime(data["kickoff"], utc=True).dt.strftime("%G-%V")
    te = data[data["season"] >= "2019/2020"]
    groups = {"v1s": V1S, "v1s+önem_farkı": V1S + ["stakes_diff"],
              "v1s+önem_ayrıntılı": V1S + ["stakes_home", "stakes_away", "stakes_total", "düşme_home", "düşme_away", "avrupa_home", "avrupa_away"],
              "v1s+eski_motivasyon_bayrakları": V1S + ["aimless_diff", "relegation_fight_diff", "title_race_diff"]}
    P = {k: [] for k in groups}
    for s in sorted(te["season"].unique()):
        tr, ts = data[data["season"] < s], data[data["season"] == s]
        for k, f in groups.items():
            P[k].append(LogisticModel(f).fit(tr).predict_proba(ts))
    y, wk = te["y"].to_numpy(), te["week"].to_numpy()
    base = rps(np.vstack(P["v1s"]), y)
    late = (te["late_season"] == 1).to_numpy()
    hi = (te["stakes_total"] >= te["stakes_total"].quantile(0.8)).to_numpy()
    out = {"not": __doc__.strip(), "maç": int(len(te)), "sonuçlar": {}}
    for k in list(groups)[1:]:
        r = rps(np.vstack(P[k]), y)
        out["sonuçlar"][k] = {"tümü": ci(base, r, wk), "sezon_sonu": ci(base[late], r[late], wk[late]),
                              "önemi_yüksek_maçlar(üst %20)": ci(base[hi], r[hi], wk[hi])}
    # Betimleyici: önem asimetrisi büyükken (ev çok daha "önemli") gerçekleşen − beklenen puan
    pv = np.vstack(P["v1s"])
    exp_pts = 3 * pv[:, 0] + pv[:, 1]
    act = np.where(y == 0, 3, np.where(y == 1, 1, 0))
    q = pd.qcut(te["stakes_diff"].to_numpy(), 5, labels=False, duplicates="drop")
    out["önem_farkı_dilimleri"] = [{"dilim": int(d), "ortalama_önem_farkı": round(float(te["stakes_diff"].to_numpy()[q == d].mean()), 3),
                                    "ev_gerçek−beklenen_puan": round(float((act - exp_pts)[q == d].mean()), 3), "maç": int((q == d).sum())}
                                   for d in np.unique(q)]
    json.dump(out, open(os.path.join(HERE, "results", "scenario_study.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(out["sonuçlar"], ensure_ascii=False)); print(out["önem_farkı_dilimleri"])


if __name__ == "__main__":
    main()
