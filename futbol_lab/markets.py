"""Tutarlı sonuç olasılıkları: tüm hedefler TEK bir ortak skor modelinden türetilir.

Model: her takımın golleri iki yarıya bölünmüş bağımsız Poisson süreçleri:
    ilk yarı  λ·f,  ikinci yarı λ·(1−f)   (f: ilk yarı gol payı, eğitim verisinden)
Bu yapı sayesinde maç sonu skoru, ilk/ikinci yarı sonucu, toplam gol, karşılıklı gol, skor dağılımı,
sonraki gol ve gol zamanlaması birbiriyle matematiksel olarak tutarlıdır (ör. ilk yarı ve ikinci yarı
skorlarının toplamının dağılımı, maç sonu skor dağılımına eşittir).

Kartlar ayrı bir hedef olarak, takımların geçmiş kart ortalamalarından Poisson ile modellenir.
"""
from __future__ import annotations

import math

import numpy as np

G = 11  # 0..10 gol


def _pois(lam: float, n: int = G) -> np.ndarray:
    k = np.arange(n)
    p = np.exp(-lam) * lam ** k / np.array([math.factorial(i) for i in k], dtype=float)
    return p / p.sum()


def _outer(lh, la, n=G):
    return np.outer(_pois(lh, n), _pois(la, n))


def _1x2(m: np.ndarray) -> np.ndarray:
    return np.array([np.tril(m, -1).sum(), np.trace(m), np.triu(m, 1).sum()])


def joint(lam_h: float, lam_a: float, f_first: float = 0.44) -> dict:
    """Yarı bazında ortak dağılımlar ve türetilen tüm hedefler."""
    h1, h2 = _outer(lam_h * f_first, lam_a * f_first), _outer(lam_h * (1 - f_first), lam_a * (1 - f_first))
    h1, h2 = h1 / h1.sum(), h2 / h2.sum()
    ft = np.zeros((G, G))
    # Maç sonu = ilk yarı + ikinci yarı (2B evrişim); G sınırında kesilir ve yeniden ölçeklenir
    for i in range(G):
        for j in range(G):
            if h1[i, j] > 1e-12:
                ft[i:, j:] += h1[i, j] * h2[: G - i, : G - j]
    ft /= ft.sum()
    ii, jj = np.indices(ft.shape)
    tot = np.bincount((ii + jj).ravel(), weights=ft.ravel())  # toplam gol dağılımı (0..2G−2)
    out = {
        "maç_sonu": _1x2(ft), "ilk_yarı": _1x2(h1), "ikinci_yarı": _1x2(h2),
        "toplam_gol": tot,
        "üst": {f"{k}.5": float(tot[k + 1:].sum()) for k in range(5)},
        "karşılıklı_gol": float(1 - ft[0, :].sum() - ft[:, 0].sum() + ft[0, 0]),
        "skor": ft,
        "ilk_yarı_skor": h1,
    }
    # İlk yarı / maç sonu (9 hücre)
    hf = np.zeros((3, 3))
    for i in range(G):
        for j in range(G):
            if h1[i, j] < 1e-12:
                continue
            r1 = 0 if i > j else 1 if i == j else 2
            sub = np.zeros((G, G))
            sub[i:, j:] = h2[: G - i, : G - j]
            hf[r1] += h1[i, j] * _1x2(sub)
    out["ilk_yarı_maç_sonu"] = hf / hf.sum()
    return out


def next_goal(lam_h: float, lam_a: float, minute: float = 0.0, intensity_left: float | None = None) -> np.ndarray:
    """Kalan sürede ilk golü kimin atacağı: [ev, deplasman, gol yok]. intensity_left: kalan gol yoğunluğu payı."""
    rem = intensity_left if intensity_left is not None else max(0.0, (90 - minute) / 90)
    lh, la = lam_h * rem, lam_a * rem
    tot = lh + la
    p_none = math.exp(-tot)
    return np.array([(1 - p_none) * lh / tot, (1 - p_none) * la / tot, p_none]) if tot > 0 else np.array([0, 0, 1.0])


def first_goal_timing(lam_h: float, lam_a: float, intensity: np.ndarray, bins=(0, 15, 30, 45, 60, 75, 96)) -> dict:
    """İlk golün hangi 15 dakikalık dilimde geleceği (dakika başına yoğunluk profiliyle). Toplam = 1."""
    lam = (lam_h + lam_a) * np.asarray(intensity, float)
    cum = np.concatenate([[0], np.cumsum(lam)])
    surv = np.exp(-cum)
    out = {}
    for lo, hi in zip(bins[:-1], bins[1:]):
        out[f"{lo}-{min(hi, 90)}{'+' if hi > 90 else ''}"] = float(surv[lo] - surv[min(hi, len(lam))])
    out["gol yok"] = float(surv[len(lam)])
    return out


def cards(rate_h: float, rate_a: float, lines=(2.5, 3.5, 4.5, 5.5)) -> dict:
    """Toplam sarı kart sayısı için üst olasılıkları (bağımsız Poisson; ayrı bir araştırma hedefi)."""
    tot = _pois(rate_h + rate_a, 20)
    return {f"{l}": float(tot[int(l + 0.5):].sum()) for l in lines}


def consistency_errors(j: dict) -> dict:
    """Matematiksel tutarlılık denetimi: 0'a yakın olmalı."""
    ft = j["skor"]
    return {
        "maç_sonu_toplam": abs(j["maç_sonu"].sum() - 1),
        "ilk_yarı_maç_sonu_marjinal": float(np.abs(j["ilk_yarı_maç_sonu"].sum(0) - j["maç_sonu"]).max()),
        "ilk_yarı_marjinal": float(np.abs(j["ilk_yarı_maç_sonu"].sum(1) - j["ilk_yarı"]).max()),
        "toplam_gol_toplam": abs(j["toplam_gol"].sum() - 1),
        "üst_2.5_skor": abs(j["üst"]["2.5"] - sum(ft[i, k] for i in range(G) for k in range(G) if i + k >= 3)),
    }


def dixon_coles(lam_h: float, lam_a: float, rho: float, n: int = G) -> np.ndarray:
    """Dixon–Coles (1997) düşük skor düzeltmesi: 0-0, 1-0, 0-1, 1-1 hücreleri ρ ile düzeltilir, yeniden ölçeklenir."""
    M = _outer(lam_h, lam_a)[:n, :n].copy()
    M[0, 0] *= 1 - lam_h * lam_a * rho
    M[0, 1] *= 1 + lam_h * rho
    M[1, 0] *= 1 + lam_a * rho
    M[1, 1] *= 1 - rho
    M = np.clip(M, 0, None)
    return M / M.sum()


def fit_rho(lams, scores, grid=np.linspace(-0.2, 0.2, 41)) -> float:
    """ρ'yu yalnızca eğitim maçlarında olabilirlikle seçer."""
    best, br = -np.inf, 0.0
    for rho in grid:
        llk = 0.0
        for (lh, la), (h, a) in zip(lams, scores):
            if h <= 1 and a <= 1:
                adj = {(0, 0): 1 - lh * la * rho, (0, 1): 1 + lh * rho, (1, 0): 1 + la * rho, (1, 1): 1 - rho}[(h, a)]
                llk += np.log(max(adj, 1e-9))
            # normalizasyon terimi: düzeltilmiş dağılımın toplamı
            llk -= np.log(1 - lh * la * rho * np.exp(-lh - la) + lh * rho * np.exp(-lh - la) * la + la * rho * np.exp(-lh - la) * lh - rho * lh * la * np.exp(-lh - la))
        if llk > best:
            best, br = llk, float(rho)
    return br
