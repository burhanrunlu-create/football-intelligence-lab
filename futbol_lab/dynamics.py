"""Maç öncesi dinamik özellikler (araştırma hipotezlerini sınamak için).

Her özellik, yalnızca o maçtan ÖNCE sonucu bilinir hale gelmiş maçlardan üretilir
(features._available_from kuralı). Maç sonrası istatistikler (şut, isabetli şut, devre
skoru, kart) yalnızca GEÇMİŞ maçlardan türetilir; aynı maçın girdisi olmaz.

Bu özellikler doğru kabul edilmiş futbol kuralları değildir: her biri bir hipotezdir ve
`research/dynamics_study.py` ile geliştirme verisinde sınanır.
"""
from __future__ import annotations

import heapq
from collections import defaultdict

import numpy as np
import pandas as pd

from .features import ELO_HOME, ELO_K, ELO_START, _available_from, _goal_mult, is_played

WINDOWS = (3, 5, 10, 20)
RELEGATED = {"Süper Lig": 3, "Premier League": 3, "La Liga": 3, "Serie A": 3, "Bundesliga": 2, "Ligue 1": 2}
EUROPE = {"Süper Lig": 4, "Premier League": 6, "La Liga": 6, "Serie A": 6, "Bundesliga": 6, "Ligue 1": 4}

# Özellik grupları: her grup bir hipotezin girdisidir.
GROUPS = {
    **{f"form_{n}": [f"pts_{n}_diff", f"gd_{n}_diff"] for n in WINDOWS},
    **{f"düzeltilmiş_form_{n}": [f"adj_{n}_diff"] for n in WINDOWS},
    "iç_dış_saha_formu": ["venue_pts_diff", "venue_gd_diff"],
    "isabetli_şut_payı": ["sot_share_diff"],
    "bitiricilik_şansı": ["finish_luck_diff"],
    "ikinci_yarı_eğilimi": ["half2_bias_diff"],
    "dinlenme": ["rest_diff", "rest_short_home", "rest_short_away"],
    "fikstür_yoğunluğu": ["load14_diff"],
    "sezon_evresi": ["early_season", "late_season"],
    "puan_durumu_motivasyonu": ["aimless_diff", "relegation_fight_diff", "title_race_diff"],
    "puan_durumu_sırası": ["rank_diff"],
}


def _team_features(hist: list, n: int, key: str) -> float:
    v = [m[key] for m in hist[-n:] if m.get(key) is not None and not np.isnan(m[key])]
    return float(np.mean(v)) if v else np.nan


def build_dynamics(df: pd.DataFrame) -> pd.DataFrame:
    """match_id indeksli özellik tablosu (girdi: normalize edilmiş, tek veya çok ligli veri)."""
    d = df.sort_values(["kickoff", "match_id"]).reset_index(drop=True)
    played = is_played(d).to_numpy()
    has = {c: c in d.columns for c in ["ht_home_goals", "home_sot"]}
    elo = defaultdict(lambda: ELO_START)
    hist = defaultdict(list)          # (lig, takım) -> maç kayıtları (sezon sınırında sıfırlanmaz)
    table = defaultdict(lambda: [0, 0, 0])  # (lig, sezon, takım) -> [puan, averaj, maç]
    season_teams: dict = {}
    for key, h, a in zip(zip(d["league"], d["season"]), d["home_team"], d["away_team"]):
        season_teams.setdefault(key, set()).update((h, a))
    pending: list = []
    rows = []

    def push_result(r_i):
        r = d.iloc[r_i]
        lg, se = r.league, r.season
        h, a, hg, ag = r.home_team, r.away_team, float(r.home_goals), float(r.away_goals)
        eh, ea = elo[(lg, h)], elo[(lg, a)]
        exp_h = 1 / (1 + 10 ** ((ea - eh - ELO_HOME) / 400))
        exp_gd = (exp_h - 0.5) * 2.4  # Elo beklentisinin kabaca gol farkı karşılığı
        delta = ELO_K * _goal_mult(int(hg - ag)) * ((1.0 if hg > ag else 0.5 if hg == ag else 0.0) - exp_h)
        elo[(lg, h)] += delta
        elo[(lg, a)] -= delta
        for team, gf, ga, home, xgd, sf, sa, h1f, h1a in [
            (h, hg, ag, True, exp_gd, r.get("home_sot"), r.get("away_sot"), r.get("ht_home_goals"), r.get("ht_away_goals")),
            (a, ag, hg, False, -exp_gd, r.get("away_sot"), r.get("home_sot"), r.get("ht_away_goals"), r.get("ht_home_goals")),
        ]:
            pts = 3 if gf > ga else 1 if gf == ga else 0
            rec = {"date": r.kickoff, "season": se, "home": home, "pts": pts, "gd": gf - ga, "adj": (gf - ga) - xgd,
                   "gf": gf, "ga": ga}
            if has["home_sot"] and pd.notna(sf) and pd.notna(sa):
                rec["sot_share"] = sf / (sf + sa) if (sf + sa) else 0.5
                rec["sot_f"], rec["sot_a"] = sf, sa
            if has["ht_home_goals"] and pd.notna(h1f) and pd.notna(h1a):
                rec["half2_bias"] = ((gf - h1f) - (ga - h1a)) - (h1f - h1a)
            hist[(lg, team)].append(rec)
            t = table[(lg, se, team)]
            t[0] += pts
            t[1] += gf - ga
            t[2] += 1

    conv = defaultdict(lambda: [0.0, 0.0])  # lig -> [gol, isabetli şut] (geçmiş)
    for i, r in enumerate(d.itertuples(index=False)):
        while pending and pending[0][0] <= r.kickoff:
            _, j = heapq.heappop(pending)
            push_result(j)
            rj = d.iloc[j]
            if has["home_sot"] and pd.notna(rj.get("home_sot")):
                conv[rj.league][0] += rj.home_goals + rj.away_goals
                conv[rj.league][1] += rj.home_sot + rj.away_sot
        lg, se = r.league, r.season
        teams = season_teams[(lg, se)]
        standings = sorted(((table[(lg, se, t)][0], table[(lg, se, t)][1], t) for t in teams), reverse=True)
        pos = {t: k + 1 for k, (_, _, t) in enumerate(standings)}
        n_teams = len(teams)
        total_games = 2 * (n_teams - 1)
        k_conv = conv[lg][0] / conv[lg][1] if conv[lg][1] > 50 else np.nan
        row = {"match_id": r.match_id}
        side = {}
        for s, team, is_home in [("h", r.home_team, True), ("a", r.away_team, False)]:
            hh = [m for m in hist[(lg, team)]]
            cur = [m for m in hh if m["season"] == se]
            f = {}
            for n in WINDOWS:
                f[f"pts_{n}"] = _team_features(hh, n, "pts")
                f[f"gd_{n}"] = _team_features(hh, n, "gd")
                f[f"adj_{n}"] = _team_features(hh, n, "adj")
            venue = [m for m in hh if m["home"] == is_home]
            f["venue_pts"] = _team_features(venue, 5, "pts")
            f["venue_gd"] = _team_features(venue, 5, "gd")
            f["sot_share"] = _team_features(hh, 10, "sot_share")
            last10 = [m for m in hh[-10:] if "sot_f" in m]
            if last10 and not np.isnan(k_conv):
                f["finish_luck"] = float(np.mean([(m["gf"] - k_conv * m["sot_f"]) - (m["ga"] - k_conv * m["sot_a"]) for m in last10]))
            else:
                f["finish_luck"] = np.nan
            f["half2_bias"] = _team_features(hh, 10, "half2_bias")
            last = hh[-1]["date"] if hh else None
            rest = (r.kickoff - last).total_seconds() / 86400 if last is not None else np.nan
            f["rest"] = min(rest, 14.0) if not np.isnan(rest) else np.nan
            f["load14"] = sum(1 for m in hh[-6:] if (r.kickoff - m["date"]).days <= 14)
            pts, gd, games = table[(lg, se, team)]
            remaining = total_games - games
            ranked = [p for p, _, _ in standings]
            n_rel = RELEGATED.get(lg, 3)
            safe_line = ranked[n_teams - n_rel - 1] if n_teams > n_rel else 0  # düşme hattının hemen üstü
            euro_line = ranked[min(EUROPE.get(lg, 6), n_teams) - 1]
            top = ranked[0]
            late = games >= 0.7 * total_games
            rel_gap = pts - ranked[n_teams - n_rel] if n_teams > n_rel else 99  # düşme hattındaki takıma fark
            f["relegation_fight"] = float(late and rel_gap <= 3 * min(remaining, 4))
            f["title_race"] = float(late and top - pts <= 3 * min(remaining, 4))
            can_euro = euro_line - pts <= 3 * remaining
            can_drop = rel_gap <= 3 * remaining
            f["aimless"] = float(late and not can_euro and not can_drop and not f["title_race"])
            f["rank"] = pos[team] / n_teams
            f["games"] = games
            f["n_hist"] = len(cur)
            side[s] = f
            del safe_line
        for k in side["h"]:
            row[f"{k}_home"] = side["h"][k]
            row[f"{k}_away"] = side["a"][k]
            if k not in ("games", "n_hist"):
                row[f"{k}_diff"] = side["h"][k] - side["a"][k]
        row["rest_short_home"] = float(side["h"]["rest"] < 4) if not np.isnan(side["h"]["rest"]) else 0.0
        row["rest_short_away"] = float(side["a"]["rest"] < 4) if not np.isnan(side["a"]["rest"]) else 0.0
        frac = min(side["h"]["games"], side["a"]["games"]) / max(total_games, 1)
        row["season_frac"] = frac
        row["early_season"] = float(frac < 0.2)
        row["late_season"] = float(frac >= 0.8)
        rows.append(row)
        if played[i]:
            heapq.heappush(pending, (_available_from(r), i))
    return pd.DataFrame(rows).set_index("match_id")
