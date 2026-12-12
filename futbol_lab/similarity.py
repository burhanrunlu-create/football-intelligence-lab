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


# --- Maç içi durum benzerliği (canlı analiz) -----------------------------------------------
# Banka satırı: [dakika, ev gol farkı, ev eksik farkı (ev kırmızı − dep kırmızı), gerçek xG farkı (şu ana kadar),
#                maç öncesi güç farkı log(λ_ev/λ_dep), nihai sonuç (0 ev,1 X,2 dep), kalan ev golü, kalan dep golü]
STATE_FEATURES = ["dakika", "gol_farkı", "eksik_farkı", "xg_farkı", "güç_farkı"]
STATE_SCALE = np.array([10.0, 1.0, 1.0, 0.6, 0.35])


def similar_states(bank: np.ndarray, target, k: int = 200, exact_score: bool = True) -> dict:
    """target: [dakika, gol_farkı, eksik_farkı, xg_farkı, güç_farkı]. Gol farkı ve eksik oyuncu farkı
    aynı olan durumlar arasından en yakın k tanesi; sonuç dağılımı, örneklem ve %90 aralıklar."""
    bank = np.asarray(bank, float)
    t = np.asarray(target, float)
    pool = bank
    if exact_score:
        m = (bank[:, 1] == np.clip(t[1], -3, 3)) & (bank[:, 2] == np.clip(t[2], -1, 1))
        pool = bank[m]
    if len(pool) == 0:
        return {"n": 0, "dağılım": None, "not": "Bu skor ve kart durumunda tarihsel örnek yok."}
    d = np.sqrt((((pool[:, :5] - t) / STATE_SCALE) ** 2).sum(1))
    idx = np.argsort(d)[: min(k, len(pool))]
    sel = pool[idx]
    n = len(sel)
    c = np.array([(sel[:, 5] == i).sum() for i in range(3)], float)
    p = c / n
    se = np.sqrt(p * (1 - p) / n)
    return {"n": int(n), "dağılım": p.round(3).tolist(), "aralık_%90": [[round(max(0, a - 1.645 * s), 3), round(min(1, a + 1.645 * s), 3)] for a, s in zip(p, se)],
            "ort_uzaklık": round(float(d[idx].mean()), 3), "kalan_gol_ev_dep": [round(float(sel[:, 6].mean()), 2), round(float(sel[:, 7].mean()), 2)],
            "uyarı": "Örneklem küçük; dağılım güvenilmez." if n < 50 else None}
