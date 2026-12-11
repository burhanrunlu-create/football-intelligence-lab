"""Satır düzeyinde veri anomalisi tespiti ve dürüst ölçümü.

Dedektörün başarısı iki sayıyla birlikte raporlanır:
- yakalama oranı (recall): gerçek hatalı satırların ne kadarı işaretlendi
- yanlış alarm oranı: temiz satırların ne kadarı boş yere işaretlendi
Yalnızca yakalama oranına bakmak, her şeyi işaretleyen bir dedektörü
mükemmel gösterir; bu yüzden ikisi ayrılmaz.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def _robust_z(x: pd.Series) -> pd.Series:
    med = x.median()
    mad = (x - med).abs().median() * 1.4826 + 1e-9
    return (x - med) / mad


def _poisson_sf(k: np.ndarray, lam: float) -> np.ndarray:
    """P(X >= k) for Poisson(lam)."""
    out = []
    for kk in k:
        if np.isnan(kk):
            out.append(np.nan)
            continue
        cdf = sum(math.exp(-lam) * lam ** i / math.factorial(i) for i in range(int(kk)))
        out.append(max(1 - cdf, 0.0))
    return np.array(out)


def _group_z(x: pd.Series, groups) -> pd.Series:
    if groups is None:
        return _robust_z(x)
    return x.groupby(groups, group_keys=False).apply(_robust_z).reindex(x.index)


def score_anomalies(feats: pd.DataFrame) -> pd.DataFrame:
    """Her satır için anomali sinyalleri ve birleşik puan (büyük = şüpheli).

    feats: build_features çıktısı (elo_diff gerekli).
    Marj ve piyasa-güç sinyalleri lig+sezon içinde ölçeklenir: kaynakta bahis
    şirketi kümesi değişince marj düzeyi kayar (ör. Süper Lig 2025/26) ve küresel
    ölçek bütün sezonu "anormal" gösterir. Bu bir geriye dönük veri denetimidir;
    sezon istatistiği tahmin girdisi olarak kullanılmaz.
    """
    s = pd.DataFrame(index=feats.index)
    groups = None
    if {"league", "season"} <= set(feats.columns):
        groups = feats["league"].astype(str) + "|" + feats["season"].astype(str)
    odds = feats[["odds_home", "odds_draw", "odds_away"]]
    over = (1.0 / odds).sum(axis=1, min_count=3)
    s["marj_z"] = _group_z(over, groups).abs()

    total = feats["home_goals"] + feats["away_goals"]
    lam = float(total.mean()) if total.notna().any() else 2.6
    tail = _poisson_sf(total.to_numpy(dtype=float), lam)
    s["gol_kuyruk"] = -np.log10(np.clip(tail, 1e-15, 1))  # 3 => p<0.001

    # Piyasa ile güç farkı arasındaki tutarsızlık (ör. ev/deplasman oranlarının yer değiştirmesi)
    p_home_mkt = (1 / odds["odds_home"]) / (1.0 / odds).sum(axis=1, min_count=3)
    p_home_elo = 1 / (1 + 10 ** (-feats["elo_diff"] / 400))
    gap = p_home_mkt - p_home_elo
    s["piyasa_güç_z"] = _group_z(gap, groups).abs()

    s["puan"] = s[["marj_z", "gol_kuyruk", "piyasa_güç_z"]].fillna(0).max(axis=1)
    return s


def inject_errors(df: pd.DataFrame, rate: float = 0.03, seed: int = 0):
    """Bilinen tipte hatalar ekler; dedektörü ölçmek için etiketli test verisi üretir."""
    rng = np.random.default_rng(seed)
    bad = df.copy()
    elig = bad.index[bad[["odds_home", "odds_draw", "odds_away"]].notna().all(axis=1) & bad["home_goals"].notna()]
    n = max(int(len(elig) * rate), 3)
    picked = rng.choice(elig, size=min(n, len(elig)), replace=False)
    kinds = np.array(["oran_ondalık_kayması", "oran_yer_değişimi", "skor_basamak_hatası"])
    labels = pd.Series("temiz", index=bad.index)
    for i, idx in enumerate(picked):
        k = kinds[i % 3]
        if k == "oran_ondalık_kayması":
            col = rng.choice(["odds_home", "odds_draw", "odds_away"])
            bad.loc[idx, col] = bad.loc[idx, col] * 10
        elif k == "oran_yer_değişimi":
            h, a = bad.loc[idx, "odds_home"], bad.loc[idx, "odds_away"]
            if abs(h - a) < 0.8:  # neredeyse eşit oranların yer değişimi tespit edilemez ve zararsızdır
                k = "oran_ondalık_kayması"
                bad.loc[idx, "odds_draw"] = bad.loc[idx, "odds_draw"] * 10
            else:
                bad.loc[idx, ["odds_home", "odds_away"]] = [a, h]
        else:
            col = rng.choice(["home_goals", "away_goals"])
            bad.loc[idx, col] = bad.loc[idx, col] + 10  # ör. 1 yerine 11
        labels[idx] = k
    return bad, labels


def detection_metrics(scores: pd.Series, labels: pd.Series, threshold: float) -> dict:
    flagged = scores >= threshold
    is_err = labels != "temiz"
    tp = int((flagged & is_err).sum())
    fp = int((flagged & ~is_err).sum())
    fn = int((~flagged & is_err).sum())
    tn = int((~flagged & ~is_err).sum())
    per_type = {k: round(float(flagged[labels == k].mean()), 3) for k in sorted(set(labels) - {"temiz"})}
    return {
        "eşik": threshold,
        "yakalama_oranı": round(tp / max(tp + fn, 1), 3),
        "yanlış_alarm_oranı": round(fp / max(fp + tn, 1), 4),
        "kesinlik": round(tp / max(tp + fp, 1), 3),
        "yanlış_alarm_sayısı": fp,
        "kaçırılan_hata": fn,
        "temiz_satır": fp + tn,
        "hatalı_satır": tp + fn,
        "türe_göre_yakalama": per_type,
    }


def threshold_table(scores: pd.Series, labels: pd.Series, thresholds=(2, 3, 4, 5, 6, 8)) -> list:
    return [detection_metrics(scores, labels, t) for t in thresholds]
