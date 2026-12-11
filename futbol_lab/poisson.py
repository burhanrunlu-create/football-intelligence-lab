"""Gol sayılarına dayalı model (zaman ağırlıklı Poisson + düşük skor düzeltmesi).

log λ_ev  = μ + h + hücum[ev]  − savunma[dep]
log λ_dep = μ     + hücum[dep] − savunma[ev]

- Her maç günü için model, yalnızca o günden ÖNCE sonucu kullanılabilir olan
  maçlarla yeniden kurulur (features._available_from kuralı).
- Eski maçların ağırlığı exp(−ξ · gün_farkı) ile azalır.
- Hücum/savunma değerleri L2 cezasıyla ortalamaya çekilir; az maçı olan takım
  (ör. yeni yükselen) ortalamaya yakın başlar.
- ρ: 0-0, 1-0, 0-1, 1-1 sonuçları için Dixon-Coles düzeltmesi.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from .features import _available_from, is_played
from .schema import normalize

MAX_GOALS = 10


@dataclass(frozen=True)
class PoissonConfig:
    xi: float = 0.003          # günlük ağırlık azalması (yarı ömür ≈ ln2/ξ gün)
    l2: float = 5.0            # hücum/savunma ceza katsayısı
    rho: float = 0.0           # düşük skor düzeltmesi
    window_days: int = 1500    # bundan eski maçlar hiç kullanılmaz

    def to_dict(self) -> dict:
        return asdict(self)


def _fit(home_idx, away_idx, hg, ag, w, n_teams, l2, theta0=None, iters=25):
    """Ağırlıklı, cezalı Poisson GLM — Newton yöntemi. θ = [μ, h, hücum(n), savunma(n)]."""
    m = len(hg)
    p = 2 + 2 * n_teams
    rows = np.arange(m)
    X = np.zeros((2 * m, p))
    X[:, 0] = 1.0
    X[:m, 1] = 1.0
    X[rows, 2 + home_idx] = 1.0
    X[rows, 2 + n_teams + away_idx] = -1.0
    X[m + rows, 2 + away_idx] = 1.0
    X[m + rows, 2 + n_teams + home_idx] = -1.0
    y = np.concatenate([hg, ag])
    ww = np.concatenate([w, w])
    pen = np.full(p, l2)
    pen[:2] = 1e-6
    theta = np.zeros(p) if theta0 is None else theta0.copy()
    if theta0 is None:
        theta[0] = math.log(max(y @ ww / ww.sum(), 0.1))
    for _ in range(iters):
        eta = np.clip(X @ theta, -10, 5)
        lam = np.exp(eta)
        grad = X.T @ (ww * (y - lam)) - pen * theta
        H = (X * (ww * lam)[:, None]).T @ X + np.diag(pen)
        step = np.linalg.solve(H, grad)
        theta += step
        if np.max(np.abs(step)) < 1e-6:
            break
    return theta


def _score_probs(lh: float, la: float, rho: float) -> np.ndarray:
    k = np.arange(MAX_GOALS + 1)
    fact = np.array([math.factorial(i) for i in k], dtype=float)
    ph = np.exp(-lh) * lh ** k / fact
    pa = np.exp(-la) * la ** k / fact
    m = np.outer(ph, pa)
    if rho:
        m[0, 0] *= 1 - lh * la * rho
        m[0, 1] *= 1 + lh * rho
        m[1, 0] *= 1 + la * rho
        m[1, 1] *= 1 - rho
        m = np.clip(m, 0, None)
    m /= m.sum()
    return np.array([np.tril(m, -1).sum(), np.trace(m), np.triu(m, 1).sum()])


def predict_point_in_time(df: pd.DataFrame, cfg: PoissonConfig, target_ids=None) -> pd.DataFrame:
    """Her hedef maç için, maç gününden önce bilinen sonuçlarla kurulmuş modelin
    ev/beraberlik/deplasman olasılıkları. Sonuç: match_id indeksli tablo."""
    d = df.copy() if pd.api.types.is_datetime64_any_dtype(df["kickoff"]) else normalize(df)
    d = d.sort_values(["kickoff", "match_id"]).reset_index(drop=True)
    played = is_played(d).to_numpy()
    avail = pd.to_datetime(pd.Series([_available_from(r) for r in d.itertuples(index=False)], dtype=object), utc=True)
    avail = avail.dt.tz_localize(None).to_numpy()
    kick = d["kickoff"].dt.tz_convert("UTC").dt.tz_localize(None).to_numpy()
    targets = d.index if target_ids is None else d.index[d["match_id"].isin(set(target_ids))]
    day = d["kickoff"].dt.floor("D")
    out = {}
    theta_prev, team_prev = None, None
    for dval, idx in d.loc[targets].groupby(day.loc[targets]).groups.items():
        cut = np.datetime64(dval.tz_convert("UTC").tz_localize(None))  # maç gününün başı
        use = played & (avail <= cut) & (kick >= cut - np.timedelta64(cfg.window_days, "D"))
        if use.sum() < 30:
            for i in idx:
                out[d.at[i, "match_id"]] = (np.nan, np.nan, np.nan, np.nan, np.nan)
            continue
        hist = d.loc[use]
        teams = pd.Index(sorted(set(hist["home_team"]) | set(hist["away_team"])))
        age = (cut - kick[use]).astype("timedelta64[D]").astype(float)
        w = np.exp(-cfg.xi * age)
        theta0 = None
        if theta_prev is not None and team_prev.equals(teams):
            theta0 = theta_prev
        theta = _fit(teams.get_indexer(hist["home_team"]), teams.get_indexer(hist["away_team"]),
                     hist["home_goals"].to_numpy(float), hist["away_goals"].to_numpy(float), w, len(teams), cfg.l2, theta0)
        theta_prev, team_prev = theta, teams
        n = len(teams)
        att = dict(zip(teams, theta[2:2 + n]))
        dfn = dict(zip(teams, theta[2 + n:]))
        for i in idx:
            h, a = d.at[i, "home_team"], d.at[i, "away_team"]
            lh = math.exp(theta[0] + theta[1] + att.get(h, 0.0) - dfn.get(a, 0.0))
            la = math.exp(theta[0] + att.get(a, 0.0) - dfn.get(h, 0.0))
            p = _score_probs(lh, la, cfg.rho)
            out[d.at[i, "match_id"]] = (p[0], p[1], p[2], lh, la)
    res = pd.DataFrame.from_dict(out, orient="index", columns=["p_home", "p_draw", "p_away", "lambda_home", "lambda_away"])
    res.index.name = "match_id"
    return res


class _ProbModel:
    def __init__(self, probs: pd.DataFrame):
        self.probs = probs

    def predict_proba(self, rows: pd.DataFrame) -> np.ndarray:
        ids = rows.index if rows.index.name == "match_id" else rows["match_id"]
        return self.probs.loc[list(ids), ["p_home", "p_draw", "p_away"]].to_numpy(float)


class PoissonVersion:
    """ModelVersion ile aynı arayüz: featurize -> fit -> predict."""

    features: list = []

    def __init__(self, name: str, cfg: PoissonConfig, description: str = ""):
        self.name, self.cfg, self.description = name, cfg, description

    def featurize(self, data: pd.DataFrame, target_ids=None) -> pd.DataFrame:
        d = normalize(data)
        base = d.set_index("match_id")
        base["is_played"] = is_played(d).to_numpy()
        probs = predict_point_in_time(d, self.cfg, target_ids)
        return base.join(probs)

    def fit(self, feats: pd.DataFrame, train_ids=None):
        # Hiperparametreler sabittir; olasılıklar her maç günü için çevrimiçi kurulur.
        self.model = _ProbModel(feats[["p_home", "p_draw", "p_away"]])
        return self

    def predict(self, feats: pd.DataFrame, ids) -> np.ndarray:
        return self.model.predict_proba(feats.loc[list(ids)])
