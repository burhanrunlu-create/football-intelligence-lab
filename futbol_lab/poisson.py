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
    promoted_prior: bool = False  # yükselen takımı ortalamaya değil, düşenlerin ortalamasına çek
    crowdless_split: bool = False  # seyircisiz dönem maçları için ayrı ev avantajı terimi
    home_xi: float | None = None  # verilirse ev avantajı, daha hızlı unutan ağırlıklarla yeniden tahmin edilir
    home_shrink: float = 200.0    # bu yeniden tahminin ana tahmine çekilme gücü (etkin maç sayısı)


# VARSAYIM: COVID-19 nedeniyle büyük Avrupa liglerinde maçların seyircisiz (veya çok sınırlı
# seyirciyle) oynandığı yaklaşık dönem. Ligden lige birkaç hafta fark eder; kesin maç bazlı
# seyirci verisi kaynakta yoktur. Bu bilgi maçtan önce bilinen bir durumdur (sızıntı değil).
CROWDLESS_START = pd.Timestamp("2020-03-08", tz="UTC")
CROWDLESS_END = pd.Timestamp("2021-06-30", tz="UTC")


def crowdless(kickoff: pd.Series) -> np.ndarray:
    return ((kickoff >= CROWDLESS_START) & (kickoff <= CROWDLESS_END)).to_numpy()

    def to_dict(self) -> dict:
        return asdict(self)


def _fit(home_idx, away_idx, hg, ag, w, n_teams, l2, theta0=None, iters=25, center=None, empty=None):
    """Ağırlıklı, cezalı Poisson GLM — Newton yöntemi.
    θ = [μ, h, hücum(n), savunma(n)] ve empty verilirse sonda h_seyircisiz (ek ev avantajı farkı)."""
    m = len(hg)
    extra = empty is not None
    p = 2 + 2 * n_teams + (1 if extra else 0)
    rows = np.arange(m)
    X = np.zeros((2 * m, p))
    X[:, 0] = 1.0
    X[:m, 1] = 1.0
    if extra:
        X[:m, -1] = empty.astype(float)
    X[rows, 2 + home_idx] = 1.0
    X[rows, 2 + n_teams + away_idx] = -1.0
    X[m + rows, 2 + away_idx] = 1.0
    X[m + rows, 2 + n_teams + home_idx] = -1.0
    y = np.concatenate([hg, ag])
    ww = np.concatenate([w, w])
    pen = np.full(p, l2)
    pen[:2] = 1e-6
    if extra:
        pen[-1] = 1e-6
    theta = np.zeros(p) if theta0 is None else theta0.copy()
    if theta0 is None:
        theta[0] = math.log(max(y @ ww / ww.sum(), 0.1))
    for _ in range(iters):
        eta = np.clip(X @ theta, -10, 5)
        lam = np.exp(eta)
        grad = X.T @ (ww * (y - lam)) - pen * (theta - (0.0 if center is None else center))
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
    if "league" in d.columns and d["league"].nunique() > 1:
        # Ligler arası maç yok: her lig kendi ortalaması ve ev avantajıyla ayrı kurulur.
        parts = [predict_point_in_time(g, cfg, target_ids) for _, g in d.groupby("league")]
        return pd.concat(parts)
    d = d.sort_values(["kickoff", "match_id"]).reset_index(drop=True)
    played = is_played(d).to_numpy()
    avail = pd.to_datetime(pd.Series([_available_from(r) for r in d.itertuples(index=False)], dtype=object), utc=True)
    avail = avail.dt.tz_localize(None).to_numpy()
    kick = d["kickoff"].dt.tz_convert("UTC").dt.tz_localize(None).to_numpy()
    seasons = list(dict.fromkeys(d["season"]))
    participants = {se: set(d.loc[d["season"] == se, "home_team"]) | set(d.loc[d["season"] == se, "away_team"]) for se in seasons}
    prev_season = {se: (seasons[i - 1] if i else None) for i, se in enumerate(seasons)}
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
        empty = crowdless(hist["kickoff"]) if cfg.crowdless_split else None
        if empty is not None and not empty.any():
            empty = None
        if empty is None and theta0 is not None and len(theta0) != 2 + 2 * len(teams):
            theta0 = None
        if empty is not None and theta0 is not None and len(theta0) != 3 + 2 * len(teams):
            theta0 = None
        args = (teams.get_indexer(hist["home_team"]), teams.get_indexer(hist["away_team"]),
                hist["home_goals"].to_numpy(float), hist["away_goals"].to_numpy(float), w, len(teams), cfg.l2)
        theta = _fit(*args, theta0, empty=empty)
        n = len(teams)
        prior_att = prior_def = 0.0
        if cfg.promoted_prior:
            season = d.at[idx[0], "season"]
            now_teams, prev_teams = participants.get(season, set()), participants.get(prev_season.get(season), set())
            promoted, relegated = now_teams - prev_teams, prev_teams - now_teams
            rel = [teams.get_loc(t) for t in relegated if t in teams]
            if prev_teams and promoted and rel:
                prior_att = float(np.mean(theta[2 + np.array(rel)]))
                prior_def = float(np.mean(theta[2 + n + np.array(rel)]))
                center = np.zeros_like(theta)
                for t in promoted:
                    if t in teams:
                        center[2 + teams.get_loc(t)] = prior_att
                        center[2 + n + teams.get_loc(t)] = prior_def
                theta = _fit(*args, theta, center=center, empty=empty)
        theta_prev, team_prev = theta, teams
        if cfg.home_xi is not None:
            # Takım güçleri sabit tutulur; yalnızca ev avantajı yakın geçmişe ağırlık verilerek
            # yeniden tahmin edilir (kapalı biçim) ve etkin maç sayısına göre ana tahmine çekilir.
            theta = theta.copy()
            hi, ai = args[0], args[1]
            base = theta[0] + theta[2 + hi] - theta[2 + n + ai] + (theta[-1] * empty if empty is not None else 0.0)
            w2 = np.exp(-cfg.home_xi * age)
            h_new = math.log(max(float(w2 @ args[2]), 1e-9) / float(w2 @ np.exp(base)))
            n_eff = float(w2.sum())
            theta[1] += n_eff / (n_eff + cfg.home_shrink) * (h_new - theta[1])
        att = dict(zip(teams, theta[2:2 + n]))
        dfn = dict(zip(teams, theta[2 + n:2 + 2 * n]))
        h_empty = theta[-1] if empty is not None else 0.0
        for i in idx:
            h, a = d.at[i, "home_team"], d.at[i, "away_team"]
            target_empty = cfg.crowdless_split and CROWDLESS_START <= d.at[i, "kickoff"] <= CROWDLESS_END
            lh = math.exp(theta[0] + theta[1] + (h_empty if target_empty else 0.0) + att.get(h, prior_att) - dfn.get(a, prior_def))
            la = math.exp(theta[0] + att.get(a, prior_att) - dfn.get(h, prior_def))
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
