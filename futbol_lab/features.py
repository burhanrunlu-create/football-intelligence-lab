"""Maç öncesi özellikler: yalnızca maç anında gerçekten bilinebilecek bilgiden.

Her maç için takım gücü (Elo) ve son form, o maçtan ÖNCE sonucu bilinir hale
gelmiş maçlardan hesaplanır. Sonucun ne zaman bilindiğine dair kayıt yoksa
"başlama + 2s15dk" çıkarımı kullanılır ve bu, kaynak sütununda
`çıkarım` olarak açıkça işaretlenir; known_at alanına yazılmaz.
"""
from __future__ import annotations

import heapq
from collections import defaultdict, deque

import numpy as np
import pandas as pd

from .schema import RESULT_AVAILABILITY_LAG

ELO_START = 1500.0
ELO_K = 20.0
ELO_HOME = 60.0
FORM_N = 5

FEATURES_BASE = ["elo_diff", "form_pts_diff", "form_gd_diff"]
FEATURES_ODDS = ["mkt_p_home", "mkt_p_draw", "mkt_p_away"]


def _goal_mult(gd: int) -> float:
    gd = abs(gd)
    return 1.0 if gd <= 1 else (1.5 if gd == 2 else (11 + gd) / 8)


def build_features(df: pd.DataFrame, use_odds: str = "verified_only") -> pd.DataFrame:
    """use_odds: 'none' | 'verified_only' (zamanı kayıtlı ve maç öncesi) .

    Zamanı bilinmeyen oranlar varsayılan olarak modele girmez.
    """
    d = df.sort_values(["kickoff", "match_id"]).reset_index(drop=True).copy()
    elo = defaultdict(lambda: ELO_START)
    form = defaultdict(lambda: deque(maxlen=FORM_N))
    pending: list = []  # yığın: (bilinir_olduğu_an, sıra, ev, dep, hg, ag)

    rows = []
    for r in d.itertuples(index=False):
        # Bu maçın başlamasından önce sonucu bilinir hale gelmiş maçları işle.
        while pending and pending[0][0] <= r.kickoff:
            _, _, h, a, hg, ag = heapq.heappop(pending)
            exp_h = 1 / (1 + 10 ** ((elo[a] - elo[h] - ELO_HOME) / 400))
            s_h = 1.0 if hg > ag else (0.5 if hg == ag else 0.0)
            delta = ELO_K * _goal_mult(int(hg - ag)) * (s_h - exp_h)
            elo[h] += delta
            elo[a] -= delta
            form[h].append((3 if hg > ag else 1 if hg == ag else 0, hg - ag))
            form[a].append((3 if ag > hg else 1 if hg == ag else 0, ag - hg))

        fh, fa = form[r.home_team], form[r.away_team]
        rows.append({
            "elo_home": elo[r.home_team],
            "elo_away": elo[r.away_team],
            "elo_diff": elo[r.home_team] + ELO_HOME - elo[r.away_team],
            "form_pts_diff": (np.mean([x[0] for x in fh]) if fh else 1.4) - (np.mean([x[0] for x in fa]) if fa else 1.4),
            "form_gd_diff": (np.mean([x[1] for x in fh]) if fh else 0.0) - (np.mean([x[1] for x in fa]) if fa else 0.0),
            "history_home": len(fh),
            "history_away": len(fa),
            "result_timing_basis": "çıkarım (başlama+2s15dk)",
        })
        if pd.notna(r.home_goals) and pd.notna(r.away_goals):
            heapq.heappush(pending, (r.kickoff + RESULT_AVAILABILITY_LAG, len(rows), r.home_team, r.away_team, r.home_goals, r.away_goals))

    feats = pd.concat([d, pd.DataFrame(rows)], axis=1)

    odds = feats[["odds_home", "odds_draw", "odds_away"]]
    inv = 1.0 / odds
    p = inv.div(inv.sum(axis=1), axis=0)
    verified = odds.notna().all(axis=1) & feats["odds_known_at"].notna() & (feats["odds_known_at"] <= feats["kickoff"])
    feats["odds_timing"] = np.where(
        odds.isna().any(axis=1), "oran yok",
        np.where(verified, "doğrulanmış", np.where(feats["odds_known_at"].isna(), "bilinmiyor", "maç sonrası")),
    )
    usable = verified if use_odds == "verified_only" else pd.Series(False, index=feats.index)
    for col, src in zip(FEATURES_ODDS, ["odds_home", "odds_draw", "odds_away"]):
        feats[col] = p[src].where(usable)
    return feats
