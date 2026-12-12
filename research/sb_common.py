"""StatsBomb verisi için ortak yardımcılar (maç kayıtları, maç öncesi λ, takım adları)."""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd


def prep(D: dict) -> dict:
    M = D["match"].copy()
    M["date"] = pd.to_datetime(M["date"])
    M = M.sort_values(["date", "match_id"]).reset_index(drop=True)
    home = dict(zip(M.match_id, M.home))
    side = lambda mid, team: "h" if team == home[mid] else "a"  # noqa: E731
    goals, reds = defaultdict(list), defaultdict(list)
    for g in D["goals"].itertuples():
        goals[g.match_id].append((g.minute, side(g.match_id, g.team)))
    for c in D["cards"].itertuples():
        if c.card in ("Red Card", "Second Yellow"):
            reds[c.match_id].append((c.minute, side(c.match_id, c.team)))
    sh = D["shots"].copy()
    sh["side"] = [side(m, t) for m, t in zip(sh.match_id, sh.team)]
    xg = sh.groupby(["match_id", "side"])["xg"].sum()
    # Maç öncesi λ: takımın o ana kadarki xG ortalamaları (yalnızca önceki maçlar), 5 maçlık önsel
    hist, lg_hist, recs = defaultdict(list), defaultdict(list), []
    for m in M.itertuples():
        xh, xa = xg.get((m.match_id, "h"), 0.0), xg.get((m.match_id, "a"), 0.0)
        L = lg_hist[m.league]
        Lh = np.mean([a for a, _ in L]) if len(L) >= 20 else 1.45
        La = np.mean([b for _, b in L]) if len(L) >= 20 else 1.15
        avg = (Lh + La) / 2

        def rate(team, i):
            h_ = hist[team]
            return (sum(v[i] for v in h_) + 5 * avg) / (len(h_) + 5)
        lam_h = Lh * rate(m.home, 0) / avg * rate(m.away, 1) / avg
        lam_a = La * rate(m.away, 0) / avg * rate(m.home, 1) / avg
        recs.append({"id": m.match_id, "league": m.league, "date": m.date, "home": m.home, "away": m.away,
                     "lam_h": lam_h, "lam_a": lam_a, "goals": sorted(goals[m.match_id]), "reds": sorted(reds[m.match_id]),
                     "end": max(float(m.end_minute), 90.0),
                     "y": 0 if m.home_score > m.away_score else 1 if m.home_score == m.away_score else 2,
                     "n_prior_h": len(hist[m.home]), "n_prior_a": len(hist[m.away])})
        hist[m.home].append((xh, xa)); hist[m.away].append((xa, xh)); L.append((xh, xa))
    return {"M": M, "recs": recs, "shots": sh, "side": side}


def state_at(rec: dict, t: float):
    sc = (sum(1 for m, s in rec["goals"] if m <= t and s == "h"), sum(1 for m, s in rec["goals"] if m <= t and s == "a"))
    rd = (sum(1 for m, s in rec["reds"] if m <= t and s == "h"), sum(1 for m, s in rec["reds"] if m <= t and s == "a"))
    return sc, rd


def p1x2(lh: float, la: float, n: int = 11) -> np.ndarray:
    k = np.arange(n)
    from math import lgamma
    lf = np.array([lgamma(i + 1) for i in k])
    ph, pa = np.exp(k * np.log(lh) - lh - lf), np.exp(k * np.log(la) - la - lf)
    M = np.outer(ph, pa)
    M /= M.sum()
    return np.array([np.tril(M, -1).sum(), np.trace(M), np.triu(M, 1).sum()])
