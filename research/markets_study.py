"""Sonuç olasılıkları (1X2 dışı hedefler) — GELİŞTİRME verisi, 6 lig, test sezonları 2021/22 sonrası.
Gol hedefleri v5'in maç öncesi λ'larından tek ortak modelle (futbol_lab.markets) türetilir; ilk yarı gol payı
yalnızca eğitim sezonlarından. Kartlar ayrı hedef: takımların son 10 maçtaki sarı kart ortalaması.
Her hedef, eğitim sezonlarındaki lig sıklıklarından oluşan taban modelle log-loss üzerinden karşılaştırılır."""
import json
import os

import numpy as np
import pandas as pd

from data import load
from devdata import development
from futbol_lab.evaluation import compare
from futbol_lab.markets import cards, joint
from futbol_lab.schema import normalize
from futbol_lab.versions import VERSIONS

HERE = os.path.dirname(os.path.abspath(__file__))
DIVS = ["T1", "E0", "SP1", "I1", "D1", "F1"]
FIRST = "2021/2022"


def ll(p):
    return -np.log(np.clip(p, 1e-9, 1))


def main():
    rows = []
    for div in DIVS:
        df = normalize(development(load(div)))
        played = df[df["match_status"] == "oynandı"].sort_values("kickoff")
        test = played[played["season"] >= FIRST]
        lam = VERSIONS["v5"].featurize(df, test["match_id"].tolist())
        tr = played[played["season"] < FIRST]
        f_first = float(tr["ht_home_goals"].sum() + tr["ht_away_goals"].sum()) / float(tr["home_goals"].sum() + tr["away_goals"].sum())
        # kart oranı: takımın son 10 maçtaki sarı kart ortalaması (yalnız önceki günler)
        hist, crate = {}, {}
        for r in played.itertuples():
            for t, y_ in [(r.home_team, r.home_yellow), (r.away_team, r.away_yellow)]:
                h = [v for d, v in hist.get(t, []) if d < r.kickoff.floor("D")][-10:]
                crate[(r.match_id, t)] = np.mean(h) if len(h) >= 3 else np.nan
            for t, y_ in [(r.home_team, r.home_yellow), (r.away_team, r.away_yellow)]:
                if pd.notna(y_):
                    hist.setdefault(t, []).append((r.kickoff.floor("D"), y_))
        for r in test.itertuples():
            lh, la = lam.at[r.match_id, "lambda_home"], lam.at[r.match_id, "lambda_away"]
            if not np.isfinite(lh) or pd.isna(r.ht_home_goals):
                continue
            j = joint(lh, la, f_first)
            hg, ag, h1, a1 = int(r.home_goals), int(r.away_goals), int(r.ht_home_goals), int(r.ht_away_goals)
            res = lambda x, y: 0 if x > y else 1 if x == y else 2  # noqa: E731
            ch, ca = crate.get((r.match_id, r.home_team)), crate.get((r.match_id, r.away_team))
            yt = (r.home_yellow + r.away_yellow) if pd.notna(r.home_yellow) else np.nan
            rows.append({"lig": r.league, "sezon": r.season, "week": r.kickoff.strftime("%G-%V"),
                         "ht": j["ilk_yarı"][res(h1, a1)], "2h": j["ikinci_yarı"][res(hg - h1, ag - a1)],
                         "ou25": j["üst"]["2.5"] if hg + ag >= 3 else 1 - j["üst"]["2.5"], "ou25_p": j["üst"]["2.5"], "ou25_y": int(hg + ag >= 3),
                         "btts": j["karşılıklı_gol"] if (hg > 0 and ag > 0) else 1 - j["karşılıklı_gol"], "btts_p": j["karşılıklı_gol"], "btts_y": int(hg > 0 and ag > 0),
                         "skor": j["skor"][min(hg, 10), min(ag, 10)], "htft": j["ilk_yarı_maç_sonu"][res(h1, a1), res(hg, ag)],
                         "toplam": j["toplam_gol"][min(hg + ag, 20)],
                         "kart45_p": cards(ch, ca)["4.5"] if np.isfinite(ch or np.nan) and np.isfinite(ca or np.nan) else np.nan,
                         "kart45_y": int(yt >= 5) if pd.notna(yt) else np.nan,
                         "_ht_y": res(h1, a1), "_2h_y": res(hg - h1, ag - a1), "_skor": (min(hg, 6), min(ag, 6)), "_htft": (res(h1, a1), res(hg, ag)),
                         "_tot": min(hg + ag, 8), "f_first": f_first})
        print(div, len(rows), flush=True)
    R = pd.DataFrame(rows)
    out = {"not": __doc__.strip(), "maç": int(len(R)), "ilk_yarı_gol_payı(eğitim)": R.groupby("lig")["f_first"].first().round(3).to_dict(), "hedefler": {}}
    # Taban: test setinde değil, aynı lig içinde sezon dışı sıklık (yalnız geçmiş sezonlar) — basitlik için test sezonundan önceki sıklıklar
    def base_prob(col_y, val_of):
        p = []
        for (lg, se), g in R.groupby(["lig", "sezon"]):
            prev = R[(R["lig"] == lg) & (R["sezon"] < se)]
            ref = prev if len(prev) > 200 else R[(R["lig"] == lg)]
            freq = ref[col_y].value_counts(normalize=True)
            p.append(pd.Series([max(freq.get(v, 0), 1e-3) for v in g[col_y]], index=g.index))
        return pd.concat(p).loc[R.index].to_numpy()
    targets = {"ilk_yarı_1X2": ("ht", "_ht_y"), "ikinci_yarı_1X2": ("2h", "_2h_y"), "üst_2.5": ("ou25", "ou25_y"),
               "karşılıklı_gol": ("btts", "btts_y"), "skor(6+ birleşik)": ("skor", "_skor"), "ilk_yarı/maç_sonu": ("htft", "_htft"),
               "toplam_gol": ("toplam", "_tot")}
    wk = R["week"].to_numpy()
    for name, (pc, yc) in targets.items():
        bp = base_prob(yc, None)
        c = compare(ll(bp), ll(R[pc].to_numpy()), 0.0, "log-loss", blocks=wk, n_boot=2000)
        out["hedefler"][name] = {"model_logloss": round(float(ll(R[pc].to_numpy()).mean()), 4), "taban_logloss": round(float(ll(bp).mean()), 4),
                                 "fark": round(c.diff, 4), "aralık": [round(c.ci_low, 4), round(c.ci_high, 4)]}
    for name, pcol, ycol in [("üst_2.5", "ou25_p", "ou25_y"), ("karşılıklı_gol", "btts_p", "btts_y"), ("kart_üst_4.5", "kart45_p", "kart45_y")]:
        m = R[[pcol, ycol]].dropna()
        q = pd.qcut(m[pcol], 5, labels=False, duplicates="drop")
        out["hedefler"].setdefault(name, {})["kalibrasyon"] = [{"tahmin": round(float(m[pcol][q == k].mean()), 3), "gerçekleşme": round(float(m[ycol][q == k].mean()), 3),
                                                                "n": int((q == k).sum())} for k in sorted(q.unique())]
    m = R[["kart45_p", "kart45_y", "lig", "sezon", "week"]].dropna()
    pk = m["kart45_p"].to_numpy()
    yk = m["kart45_y"].to_numpy()
    base_k = m.groupby("lig")["kart45_y"].transform("mean").to_numpy()
    lk = lambda p: -(yk * np.log(np.clip(p, 1e-9, 1)) + (1 - yk) * np.log(np.clip(1 - p, 1e-9, 1)))  # noqa: E731
    c = compare(lk(base_k), lk(pk), 0.0, "log-loss", blocks=m["week"].to_numpy(), n_boot=2000)
    out["hedefler"]["kart_üst_4.5"].update({"model_logloss": round(float(lk(pk).mean()), 4), "taban_logloss(lig ort., iyimser)": round(float(lk(base_k).mean()), 4),
                                            "fark": round(c.diff, 4), "aralık": [round(c.ci_low, 4), round(c.ci_high, 4)], "maç": int(len(m))})
    json.dump(out, open(os.path.join(HERE, "results", "markets_study.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "kalibrasyon"} for k, v in out["hedefler"].items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
