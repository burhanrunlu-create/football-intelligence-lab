"""Benzer tarihsel maç motoru (Historical Similarity Engine).

Bir maçın maç öncesi özellik vektörüne (güç farkı, isabetli şut payı farkı, form, mekân formu,
sezon evresi) en yakın GEÇMİŞ maçları bulur. Ölçekleme yalnızca hedef tarihten önceki maçlarla
yapılır. Benzer maçların sonuç dağılımı hem açıklama ("buna benzeyen maçlarda ne oldu?") hem de
bir tahmin olarak kullanılabilir; tahmin değeri research/model_diagnostics.py'de sınanır.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FEATURES = ["elo_diff", "sot_share_diff", "pts_5_diff", "venue_gd_diff", "season_frac"]
WEIGHTS = np.array([2.0, 1.0, 0.5, 0.5, 0.5])


def _matrix(df: pd.DataFrame, mu, sd) -> np.ndarray:
    x = (df[FEATURES].to_numpy(float) - mu) / sd
    return np.nan_to_num(x, nan=0.0) * WEIGHTS


def similar(history: pd.DataFrame, target: pd.Series, k: int = 50) -> pd.DataFrame:
    """history: oynanmış maçlar (özellikler + home_goals/away_goals + kickoff). Yalnızca hedeften
    önce oynanmış olanlar kullanılır."""
    h = history[history["kickoff"] < target["kickoff"]]
    if not len(h):
        return h.assign(distance=[])
    raw = h[FEATURES].to_numpy(float)
    mu, sd = np.nanmean(raw, 0), np.nanstd(raw, 0) + 1e-9
    x = _matrix(h, mu, sd)
    t = _matrix(target.to_frame().T, mu, sd)[0]
    dist = np.sqrt(((x - t) ** 2).sum(1))
    idx = np.argsort(dist)[:k]
    return h.iloc[idx].assign(distance=dist[idx])


def outcome_distribution(sim: pd.DataFrame, prior=(0.45, 0.27, 0.28), prior_n: float = 10.0) -> np.ndarray:
    """Benzer maçlardaki ev/beraberlik/deplasman payı (küçük örneklem için önselle düzeltilmiş)."""
    if not len(sim):
        return np.array(prior)
    hg, ag = sim["home_goals"].to_numpy(), sim["away_goals"].to_numpy()
    c = np.array([(hg > ag).sum(), (hg == ag).sum(), (hg < ag).sum()], float)
    p = c + prior_n * np.array(prior)
    return p / p.sum()


def knn_predict(history: pd.DataFrame, targets: pd.DataFrame, k: int = 150) -> np.ndarray:
    """Toplu tahmin: her hedef için yalnızca ondan önceki maçlar (vektörleştirilmiş, gün gün)."""
    out = np.zeros((len(targets), 3))
    hist = history.sort_values("kickoff")
    hk = hist["kickoff"].to_numpy()
    raw_all = hist[FEATURES].to_numpy(float)
    res = np.sign(hist["home_goals"].to_numpy() - hist["away_goals"].to_numpy())
    onehot = np.stack([res > 0, res == 0, res < 0], 1).astype(float)
    tk = targets["kickoff"].to_numpy()
    traw = targets[FEATURES].to_numpy(float)
    for day in np.unique(tk.astype("datetime64[D]")):
        sel = tk.astype("datetime64[D]") == day
        n = np.searchsorted(hk.astype("datetime64[D]"), day)  # bu günden önceki maçlar
        if n < k:
            out[sel] = (0.45, 0.27, 0.28)
            continue
        raw = raw_all[:n]
        mu, sd = np.nanmean(raw, 0), np.nanstd(raw, 0) + 1e-9
        x = np.nan_to_num((raw - mu) / sd, nan=0.0) * WEIGHTS
        t = np.nan_to_num((traw[sel] - mu) / sd, nan=0.0) * WEIGHTS
        d = ((t[:, None, :] - x[None, :, :]) ** 2).sum(2)
        nn = np.argpartition(d, k, axis=1)[:, :k]
        c = onehot[:n][nn].sum(1) + 10 * np.array([0.45, 0.27, 0.28])
        out[sel] = c / c.sum(1, keepdims=True)
    return out
