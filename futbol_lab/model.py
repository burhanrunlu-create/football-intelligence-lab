"""Basit, açıklanabilir olasılık modelleri (yalnızca numpy).

- FrequencyBaseline: eğitim verisindeki ev/beraberlik/deplasman oranları.
- LogisticModel: çok sınıflı lojistik regresyon (L2 düzenlileştirmeli).
"""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from .schema import outcome


class FrequencyBaseline:
    name = "sıklık_tabanı"
    features: list = []

    def fit(self, df: pd.DataFrame):
        y = outcome(df["home_goals"], df["away_goals"])
        self.p = np.bincount(y, minlength=3) / len(y)
        return self

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        return np.tile(self.p, (len(df), 1))


class LogisticModel:
    def __init__(self, features: list, l2: float = 1e-2, iters: int = 800, lr: float = 0.5, version: str = "v?"):
        self.features = list(features)
        self.l2, self.iters, self.lr, self.version = l2, iters, lr, version

    @property
    def name(self) -> str:
        return f"lojistik_{self.version}"

    def _x(self, df: pd.DataFrame) -> np.ndarray:
        x = df[self.features].to_numpy(dtype=float)
        x = (x - self.mu) / self.sd
        return np.hstack([np.ones((len(x), 1)), np.nan_to_num(x, nan=0.0)])

    def fit(self, df: pd.DataFrame):
        df = df.dropna(subset=self.features)
        raw = df[self.features].to_numpy(dtype=float)
        self.mu, self.sd = raw.mean(0), raw.std(0) + 1e-9
        x = self._x(df)
        y = np.eye(3)[outcome(df["home_goals"], df["away_goals"])]
        w = np.zeros((x.shape[1], 3))
        for _ in range(self.iters):
            p = _softmax(x @ w)
            g = x.T @ (p - y) / len(x) + self.l2 * np.vstack([np.zeros((1, 3)), w[1:]])
            w -= self.lr * g
        self.w = w
        return self

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        return _softmax(self._x(df) @ self.w)

    def fingerprint(self) -> str:
        blob = json.dumps({"f": self.features, "w": np.round(self.w, 8).tolist(), "l2": self.l2})
        return hashlib.sha256(blob.encode()).hexdigest()[:12]


def _softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def rps(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Sıralı olasılık skoru (maç başına). Düşük = iyi. Sonuçlar sıralı
    olduğu için (ev > beraberlik > deplasman) futbolda standart ölçüdür."""
    o = np.eye(3)[y]
    cp, co = np.cumsum(p, 1)[:, :2], np.cumsum(o, 1)[:, :2]
    return ((cp - co) ** 2).sum(1) / 2


def log_loss(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    return -np.log(np.clip(p[np.arange(len(y)), y], 1e-12, 1))
