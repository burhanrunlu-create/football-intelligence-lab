"""Haftalık hata araştırması için nokta-zamanlı geliştirme tablosu (YALNIZCA ≤ 2024/25).

Her maç için, maç gününden ÖNCE bilinen bilgilerle üretimdeki gibi hesaplanan:
* 1X2: yürürlükteki sürüm (beş büyük ligde v8, diğerlerinde v1); lojistik bileşenler test sezonundan
  önceki sezonlarla eğitilir (üretim sezon içi maçları da kullanır; bu küçük fark muhafazakârdır).
* Toplam gol: v5 λ'ları ve v5g (λ toplamı önceki tamamlanmış sezonun lig ortalamasına w=0,5 büzülür).
* Piyasa: football-data.co.uk ortalama (kapanış öncesi) 1X2 ve 2,5 alt/üst oranları, marjı orantılı silinmiş.
* H19/H21/H22 adaylarının ham girdileri: sezon içi lig gol ortalaması (maç gününe kadar), ev sahibinin iç sahadaki ve
  deplasmanın dış sahadaki maç başı toplam golü (bu sezon), iki takımın son 5 maçının toplam gol ortalaması.
Mühürlü sezonlar (2025/26 ve sonrası) indirilmez; ayrıca `devdata.development` uygulanır.
Çıktı: data/raw/weekly_table.csv (git dışı, yeniden üretilebilir)."""
import os
import sys
from collections import defaultdict, deque

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, ROOT]

from data import CACHE, load  # noqa: E402
from devdata import assert_development, development  # noqa: E402
from futbol_lab.schema import normalize  # noqa: E402
from futbol_lab.sources.football_data import TEAM_ALIASES  # noqa: E402
from futbol_lab.versions import VERSIONS  # noqa: E402
from selection_validation import DIVS  # noqa: E402

BIG5 = {"E0", "SP1", "I1", "D1", "F1"}
TABLE_SEASONS = ["2021/2022", "2022/2023", "2023/2024", "2024/2025"]
LAST_DEV_YEAR = 2024  # 2024/25


def ou_odds(div: str) -> dict:
    out = {}
    for y in range(2017, LAST_DEV_YEAR + 1):
        code = f"{y % 100:02d}{(y + 1) % 100:02d}"
        p = os.path.join(CACHE, f"{div}_{code}.csv")
        if not os.path.exists(p):
            continue
        raw = pd.read_csv(p, encoding="utf-8", encoding_errors="replace", on_bad_lines="skip")
        raw.columns = [c.lstrip("") for c in raw.columns]
        cols = next((c for c in [("Avg>2.5", "Avg<2.5"), ("BbAv>2.5", "BbAv<2.5"), ("B365>2.5", "B365<2.5")] if set(c) <= set(raw.columns)), None)
        if cols is None:
            continue
        date = pd.to_datetime(raw["Date"], dayfirst=True, errors="coerce", format="mixed")
        season = f"{y}{y + 1}"
        for d, h, a, o, u in zip(date, raw["HomeTeam"], raw["AwayTeam"], raw[cols[0]], raw[cols[1]]):
            if pd.isna(d) or not isinstance(h, str):
                continue
            h, a = TEAM_ALIASES.get(h.strip(), (h.strip(),))[0], TEAM_ALIASES.get(str(a).strip(), (str(a).strip(),))[0]
            out[f"{div}-{season}-{d:%Y%m%d}-{h}-{a}".replace(" ", "_")] = (pd.to_numeric(o, errors="coerce"), pd.to_numeric(u, errors="coerce"))
    return out


def goal_context(pl: pd.DataFrame) -> pd.DataFrame:
    """Maç gününden önceki maçlardan: sezon içi lig ortalaması, mekâna özel toplam gol, son 5 maç toplam golü."""
    pl = pl.sort_values("kickoff")
    lg = defaultdict(lambda: [0, 0.0])            # sezon -> [maç, gol]
    venue = defaultdict(lambda: [0, 0.0])         # (sezon, takım, 'ev'/'dep') -> [maç, toplam gol]
    last = defaultdict(lambda: deque(maxlen=5))   # takım -> son 5 maç toplam golleri
    rows = {}
    for day, g in pl.groupby(pl["kickoff"].dt.floor("D"), sort=True):
        for r in g.itertuples():
            s = r.season
            n, t = lg[s]
            hv, av = venue[(s, r.home_team, "ev")], venue[(s, r.away_team, "dep")]
            l5h, l5a = last[r.home_team], last[r.away_team]
            rows[r.match_id] = {"lig_n": n, "lig_ort_cari": t / n if n else np.nan,
                                "ev_iç_n": hv[0], "ev_iç_top": hv[1] / hv[0] if hv[0] else np.nan,
                                "dep_dış_n": av[0], "dep_dış_top": av[1] / av[0] if av[0] else np.nan,
                                "son5_ev_n": len(l5h), "son5_ev_top": float(np.mean(l5h)) if l5h else np.nan,
                                "son5_dep_n": len(l5a), "son5_dep_top": float(np.mean(l5a)) if l5a else np.nan}
        for r in g.itertuples():  # gün bitti: bu günün sonuçları ancak ertesi günden itibaren kullanılır
            tot = float(r.home_goals + r.away_goals)
            lg[r.season][0] += 1; lg[r.season][1] += tot
            for key in [(r.season, r.home_team, "ev"), (r.season, r.away_team, "dep")]:
                venue[key][0] += 1; venue[key][1] += tot
            last[r.home_team].append(tot); last[r.away_team].append(tot)
    return pd.DataFrame.from_dict(rows, orient="index")


def league_rows(div: str) -> pd.DataFrame:
    df = normalize(development(load(div, 2017, LAST_DEV_YEAR)))
    assert_development(df)
    pl = df[df["match_status"] == "oynandı"].sort_values("kickoff")
    target = pl[pl["season"].isin(TABLE_SEASONS)]
    if not len(target):
        return pd.DataFrame()
    ids = target["match_id"].tolist()
    f1s = VERSIONS["v1s"].featurize(df, ids)
    f5 = VERSIONS["v5"].featurize(df, ids)
    ctx = goal_context(pl)
    ou = ou_odds(div)
    out = []
    for s in TABLE_SEASONS:
        te = target[target["season"] == s]
        prior = pl[pl["season"] < s]
        if not len(te) or len(prior) < 300:
            continue
        seasons = sorted(prior["season"].unique())
        Lp = float((prior[prior["season"] == seasons[-1]][["home_goals", "away_goals"]].sum(axis=1)).mean())
        tr = prior["match_id"].tolist()
        v1, v1s = VERSIONS["v1"], VERSIONS["v1s"]
        v1.fit(f1s, tr); p1 = v1.predict(f1s, te["match_id"])
        if div in BIG5:
            v1s.fit(f1s, tr); p1s = v1s.predict(f1s, te["match_id"])
        for i, r in enumerate(te.itertuples()):
            lh, la = f5.at[r.match_id, "lambda_home"], f5.at[r.match_id, "lambda_away"]
            p5 = f5.loc[r.match_id, ["p_home", "p_draw", "p_away"]].to_numpy(float)
            pin = (p1s[i] + p5) / 2 if div in BIG5 else p1[i]
            o, u = ou.get(r.match_id, (np.nan, np.nan))
            c = ctx.loc[r.match_id]
            out.append({"match_id": r.match_id, "div": div, "lig": r.league, "sezon": s, "tarih": r.kickoff.strftime("%Y-%m-%d"),
                        "hafta": r.kickoff.strftime("%G-%V"), "ay": r.kickoff.month, "hg": int(r.home_goals), "ag": int(r.away_goals),
                        "p1": pin[0], "px": pin[1], "p2": pin[2], "lh": lh, "la": la, "L_önceki": Lp,
                        "oh": r.odds_home, "od": r.odds_draw, "oa": r.odds_away, "o_üst": o, "o_alt": u, **c.to_dict()})
        print(div, s, len(te), flush=True)
    return pd.DataFrame(out)


def main():
    T = pd.concat([league_rows(d) for d in DIVS], ignore_index=True)
    path = os.path.join(CACHE, "weekly_table.csv")
    T.to_csv(path, index=False)
    print(path, len(T))


if __name__ == "__main__":
    main()
