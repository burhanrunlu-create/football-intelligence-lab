"""Motivasyon ve senaryo motoru.

Puan tablosundaki sıra tek başına motivasyon göstergesi değildir. Bunun yerine, sezonun kalanı
Monte Carlo ile simüle edilir ve bir maçın sonucunun (galibiyet / beraberlik / mağlubiyet) her
takımın şampiyonluk, Avrupa kupası ve küme düşme olasılığını ne kadar değiştirdiği hesaplanır.
Bu değişim ("maçın önemi") bir hipotez girdisidir; tahmine katkısı geliştirme verisinde sınanır.

Simülasyonda yalnızca maç anında bilinen bilgi kullanılır: o ana kadarki puanlar, o anki Elo
güçleri ve fikstür (fikstür önceden ilan edilir; sonuç bilgisi değildir).
"""
from __future__ import annotations

import numpy as np


def match_probs(elo_h, elo_a, home=60.0, draw=0.26):
    """Elo farkından basit ev/beraberlik/deplasman olasılığı (simülasyon için)."""
    e = 1 / (1 + 10 ** ((np.asarray(elo_a) - np.asarray(elo_h) - home) / 400))
    ph = np.clip(e - draw / 2, 0.02, 0.96)
    pa = np.clip(1 - e - draw / 2, 0.02, 0.96)
    pd_ = 1 - ph - pa
    return np.stack([ph, pd_, pa], 1)


def simulate(points: dict, fixtures: list, probs: np.ndarray, n: int = 400, seed: int = 0):
    """points: takım -> mevcut puan; fixtures: [(ev, dep)] kalan maçlar; probs: (len, 3).
    Döner: takımlar, son puan matrisi (n × takım), maç sonuçları (n × maç: 0/1/2)."""
    teams = sorted(points)
    idx = {t: i for i, t in enumerate(teams)}
    rng = np.random.default_rng(seed)
    pts = np.tile(np.array([points[t] for t in teams], float), (n, 1))
    res = np.zeros((n, len(fixtures)), dtype=np.int8)
    if fixtures:
        u = rng.random((n, len(fixtures)))
        c = np.cumsum(probs, 1)
        res = (u[:, :, None] > c[None, :, :2]).sum(2).astype(np.int8)
        hi = np.array([idx[h] for h, _ in fixtures])
        ai = np.array([idx[a] for _, a in fixtures])
        add_h = np.where(res == 0, 3, np.where(res == 1, 1, 0))
        add_a = np.where(res == 2, 3, np.where(res == 1, 1, 0))
        for k in range(len(fixtures)):
            pts[:, hi[k]] += add_h[:, k]
            pts[:, ai[k]] += add_a[:, k]
    pts += rng.random(pts.shape) * 1e-3  # eşitlikte rastgele sıralama (averaj simüle edilmez)
    return teams, pts, res


def outcomes(pts: np.ndarray, n_europe: int, n_relegated: int) -> dict:
    """Her simülasyonda her takım için: şampiyon / Avrupa / düşme göstergeleri (n × takım)."""
    order = np.argsort(-pts, 1)
    rank = np.empty_like(order)
    rows = np.arange(pts.shape[0])[:, None]
    rank[rows, order] = np.arange(pts.shape[1])[None, :]
    T = pts.shape[1]
    return {"şampiyonluk": rank == 0, "avrupa": rank < n_europe, "düşme": rank >= T - n_relegated}


def match_stakes(teams, pts, res, fixtures, targets, n_europe, n_relegated) -> dict:
    """targets: fixtures içindeki indeksler. Her hedef maç ve her takım için, galibiyet ile mağlubiyet
    arasındaki olasılık farkı (şampiyonluk, Avrupa, düşme) ve toplam önem."""
    oc = outcomes(pts, n_europe, n_relegated)
    idx = {t: i for i, t in enumerate(teams)}
    out = {}
    for k in targets:
        h, a = fixtures[k]
        r = res[:, k]
        row = {}
        for side, team, win, loss in [("home", h, 0, 2), ("away", a, 2, 0)]:
            i = idx[team]
            tot = 0.0
            for name, m in oc.items():
                w, l_ = r == win, r == loss
                if w.sum() < 10 or l_.sum() < 10:
                    d = 0.0
                else:
                    d = float(m[w, i].mean() - m[l_, i].mean())
                row[f"{name}_{side}"] = d
                tot += abs(d)
            row[f"stakes_{side}"] = tot
        row["stakes_diff"] = row["stakes_home"] - row["stakes_away"]
        row["stakes_total"] = row["stakes_home"] + row["stakes_away"]
        out[k] = row
    return out


def season_probabilities(teams, pts, n_europe, n_relegated) -> dict:
    oc = outcomes(pts, n_europe, n_relegated)
    return {t: {k: float(v[:, i].mean()) for k, v in oc.items()} for i, t in enumerate(teams)}
