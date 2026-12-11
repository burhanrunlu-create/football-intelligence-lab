"""SENTETİK örnek veri üreteci.

Üretilen veriler gerçek maçlar DEĞİLDİR; yalnızca altyapıyı denemek için.
Eski sezonlarda oranların kayıt zamanı (odds_known_at) bilinçli olarak
boş bırakılır: gerçek tarihsel arşivlerde de bu bilgi çoğu zaman yoktur
ve sistem onu uydurmamalıdır.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def generate(n_teams: int = 18, seasons=(2019, 2020, 2021, 2022, 2023, 2024), seed: int = 7,
             timed_from_season: int = 2023, upcoming: int = 9, league: str = "SENTETİK LİG") -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    teams = [f"Takım {chr(65 + i)}" for i in range(n_teams)]
    strength = rng.normal(0, 0.35, n_teams)
    rows = []
    for season in seasons:
        strength = 0.8 * strength + rng.normal(0, 0.2, n_teams)  # sezonlar arası güç değişimi
        home_adv = 0.25 if season != 2020 else 0.08  # seyircisiz sezon: düşük ev avantajı
        start = pd.Timestamp(f"{season}-08-10 17:00", tz="UTC")
        rounds = _round_robin(n_teams, rng)
        for r_i, rnd in enumerate(rounds):
            day = start + pd.Timedelta(days=7 * r_i)
            for m_i, (h, a) in enumerate(rnd):
                ko = day + pd.Timedelta(days=m_i % 3, hours=int(m_i % 2) * 3)
                lam_h = np.exp(0.15 + home_adv + strength[h] - strength[a])
                lam_a = np.exp(0.15 + strength[a] - strength[h])
                ph, pd_, pa = _outcome_probs(lam_h, lam_a)
                noise = rng.normal(0, 0.03, 3)
                p = np.clip(np.array([ph, pd_, pa]) + noise, 0.03, None)
                p = np.clip(p / p.sum(), 0.02, 0.88)
                p = p / p.sum() * 1.06  # %6 bahis marjı
                rows.append({
                    "match_id": f"{season}-{r_i + 1:02d}-{m_i + 1:02d}",
                    "league": league, "season": f"{season}/{season + 1}",
                    "kickoff": ko.isoformat(),
                    "home_team": teams[h], "away_team": teams[a],
                    "home_goals": int(rng.poisson(lam_h)), "away_goals": int(rng.poisson(lam_a)),
                    "odds_home": round(1 / p[0], 2), "odds_draw": round(1 / p[1], 2), "odds_away": round(1 / p[2], 2),
                    "odds_known_at": (ko - pd.Timedelta(hours=2)).isoformat() if season >= timed_from_season else None,
                })
    df = pd.DataFrame(rows)
    # Son birkaç maçı "henüz oynanmamış" yap: tahmin hedefi.
    if upcoming:
        last = df.index[-upcoming:]
        df.loc[last, ["home_goals", "away_goals"]] = np.nan
    return df


def _round_robin(n: int, rng) -> list:
    """Çift devreli fikstür: her takım her turda bir kez oynar."""
    idx = list(range(n))
    rng.shuffle(idx)
    first = []
    for r in range(n - 1):
        pairs = [(idx[i], idx[n - 1 - i]) for i in range(n // 2)]
        first.append([(a, b) if (r + k) % 2 else (b, a) for k, (a, b) in enumerate(pairs)])
        idx = [idx[0]] + [idx[-1]] + idx[1:-1]
    second = [[(b, a) for a, b in rnd] for rnd in first]
    return first + second


def _outcome_probs(lh: float, la: float, kmax: int = 10):
    from math import exp, factorial

    ph = [exp(-lh) * lh ** k / factorial(k) for k in range(kmax)]
    pa = [exp(-la) * la ** k / factorial(k) for k in range(kmax)]
    m = np.outer(ph, pa)
    return float(np.tril(m, -1).sum()), float(np.trace(m)), float(np.triu(m, 1).sum())
