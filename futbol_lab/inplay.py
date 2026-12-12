"""Maç içi (canlı) olasılık modeli ve olay verisinden maç akışı bölümleri.

Model: kalan süredeki goller, iki bağımsız Poisson ile:
    kalan_λ_ev = λ_ev(maç öncesi) × kalan_yoğunluk(t) × çarpan(skor durumu) × çarpan(eksik oyuncu)
Kalan yoğunluk, eğitim maçlarındaki gol zamanlaması dağılımından; skor durumu ve kırmızı kart
çarpanları eğitim maçlarında "gözlenen gol / beklenen gol" oranından tahmin edilir. Hepsi
hipotezdir: yeniden oynatma testinde (research/inplay_study.py) sade modelle karşılaştırılır.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

MAX_G = 10
BINS = np.arange(0, 96, 1.0)  # dakika ızgarası (uzatmalar 90–95 içinde toplanır)


def segments(goals: list, reds: list, end: float = 90.0):
    """goals: [(dakika, 'h'|'a')], reds: [(dakika, 'h'|'a')] -> bölümler:
    (başlangıç, bitiş, ev_gol_farkı, ev_eksik_farkı) — ev_eksik_farkı = (ev kırmızı − dep kırmızı)."""
    pts = sorted({0.0, end, *[m for m, _ in goals if m < end], *[m for m, _ in reds if m < end]})
    out = []
    for s, e in zip(pts[:-1], pts[1:]):
        gd = sum(1 if t == "h" else -1 for m, t in goals if m <= s)
        rd = sum(1 if t == "h" else -1 for m, t in reds if m <= s)
        out.append((s, e, gd, rd))
    return out


def _state(gd: int) -> int:
    return int(max(-2, min(2, gd)))


def _pois(lam: float) -> np.ndarray:
    k = np.arange(MAX_G + 1)
    return np.exp(-lam) * lam ** k / np.array([math.factorial(i) for i in k], dtype=float)


@dataclass
class LiveModel:
    """Eğitim maçlarıyla kurulur; `use_state=False, use_red=False, uniform_time=True` sade modeldir."""
    use_state: bool = True
    use_red: bool = True
    uniform_time: bool = False
    intensity: np.ndarray = field(default_factory=lambda: np.ones(len(BINS)) / len(BINS))
    state_mult: dict = field(default_factory=lambda: {s: 1.0 for s in range(-2, 3)})
    red_mult: dict = field(default_factory=lambda: {r: 1.0 for r in (-1, 0, 1)})

    def remaining(self, t: float, end: float = 95.0) -> float:
        if self.uniform_time:
            return max(0.0, (90.0 - min(t, 90.0)) / 90.0)
        cum = np.concatenate([[0], np.cumsum(self.intensity)])
        i = int(min(max(t, 0), len(BINS)))
        return float(1 - cum[i])

    def _share(self, s: float, e: float) -> float:
        return self.remaining(s) - self.remaining(e)

    def fit(self, matches: list):
        """matches: [{'lam_h', 'lam_a', 'goals', 'reds', 'end'}] (eğitim)."""
        mins = [min(m_, 95.0) for mt in matches for m_, _ in mt["goals"]]
        hist = np.histogram(mins, bins=np.append(BINS, 96.0))[0].astype(float) + 0.5
        self.intensity = hist / hist.sum()
        obs_s, exp_s = {s: 0.0 for s in range(-2, 3)}, {s: 0.0 for s in range(-2, 3)}
        obs_r, exp_r = {r: 0.0 for r in (-1, 0, 1)}, {r: 0.0 for r in (-1, 0, 1)}
        for mt in matches:
            for s, e, gd, rd in segments(mt["goals"], mt["reds"], mt["end"]):
                sh = self._share(s, e)
                gh = sum(1 for m_, t in mt["goals"] if s < m_ <= e and t == "h")
                ga = sum(1 for m_, t in mt["goals"] if s < m_ <= e and t == "a")
                # takım bakış açısından: ev için durum gd, deplasman için −gd
                for st, obs, lam in [(_state(gd), gh, mt["lam_h"]), (_state(-gd), ga, mt["lam_a"])]:
                    obs_s[st] += obs
                    exp_s[st] += lam * sh
                r_h, r_a = int(np.clip(-rd, -1, 1)), int(np.clip(rd, -1, 1))  # +1 = rakip eksik (sayısal üstünlük)
                obs_r[r_h] += gh
                exp_r[r_h] += mt["lam_h"] * sh
                obs_r[r_a] += ga
                exp_r[r_a] += mt["lam_a"] * sh
        # Az gözlemli hücreler 1'e doğru çekilir (k = 5 beklenen gol eşdeğeri).
        self.state_mult = {s: (obs_s[s] + 5) / (exp_s[s] + 5) for s in obs_s}
        self.red_mult = {r: (obs_r[r] + 5) / (exp_r[r] + 5) for r in obs_r}
        base_s, base_r = self.state_mult[0], self.red_mult[0]
        self.state_mult = {k: v / base_s for k, v in self.state_mult.items()}
        self.red_mult = {k: v / base_r for k, v in self.red_mult.items()}
        return self

    def predict(self, lam_h: float, lam_a: float, t: float, score=(0, 0), red=(0, 0)) -> np.ndarray:
        """t dakikasında, mevcut skor ve kırmızı kartlarla nihai ev/beraberlik/deplasman olasılığı."""
        rem = self.remaining(t)
        gd = score[0] - score[1]
        mh = ma = 1.0
        if self.use_state:
            mh *= self.state_mult[_state(gd)]
            ma *= self.state_mult[_state(-gd)]
        if self.use_red:
            adv_h = int(np.clip(red[1] - red[0], -1, 1))
            mh *= self.red_mult[adv_h]
            ma *= self.red_mult[-adv_h]
        ph, pa = _pois(lam_h * rem * mh), _pois(lam_a * rem * ma)
        m = np.outer(ph, pa)
        m /= m.sum()
        i = np.arange(MAX_G + 1)
        final = (i[:, None] + score[0]) - (i[None, :] + score[1])
        return np.array([m[final > 0].sum(), m[final == 0].sum(), m[final < 0].sum()])

    def to_dict(self) -> dict:
        return {"durum_çarpanı": {str(k): round(v, 3) for k, v in self.state_mult.items()},
                "sayısal_üstünlük_çarpanı": {str(k): round(v, 3) for k, v in self.red_mult.items()},
                "yoğunluk": [round(float(v), 5) for v in self.intensity]}
