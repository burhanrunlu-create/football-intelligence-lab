"""Skor dağılımı modelleri karşılaştırması (araştırma; aktif sistemi değiştirmez).

Aynı maç öncesi gol beklentileri (v5 Poisson takım güçleri, maç anında bilinenle; λ_ev, λ_dep) üzerine farklı ortak skor dağılımları:
  P   bağımsız Poisson (yürürlükteki temel)
  DC  Dixon-Coles düşük skor düzeltmesi (ρ)
  BP  iki değişkenli Poisson (ortak bileşen λ3; marjinal ortalamalar korunur)
  NB  bağımsız Negatif Binom (aşırı yayılım r)
  DI  beraberlik şişirmeli Poisson (köşegen çarpanı 1+δ)
  DCs DC + gol ölçeği (λ'lar s ile çarpılır)

Veri: 21 lig, mühürlü setler `devdata.development` ile dışarıda. Parametreler 2019/20–2022/23'te (eğitim) en büyük olabilirlikle seçilir;
değerlendirme 2023/24–2024/25 (zaman dışı; bu modellerin hiçbir ayarında kullanılmadı). 2025/26 kullanılmaz: 5 büyük lig ve
Süper Lig için açılmış kilitli setler (D/E/B), diğer 15 lig için v5g onay seti olarak harcandı; yeniden kullanılmaz.
Karar kuralı (sonuçlardan önce): bir alternatif, Poisson'a göre tam skor log-loss farkının blok önyükleme %95 aralığının
üst ucu < 0 ve fark ≤ −0,002 ise "daha iyi" sayılır; aksi halde belirsiz. Aktifleşme için ayrıca ileriye dönük gölge kayıt gerekir.
"""
from __future__ import annotations

import json
import os
import sys
from math import lgamma

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from data import CACHE, load  # noqa: E402
from devdata import development  # noqa: E402
from futbol_lab.schema import normalize  # noqa: E402
from futbol_lab.versions import VERSIONS  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DIVS = ["E0", "E1", "E2", "E3", "SC0", "SC1", "SC2", "SC3", "D1", "D2", "I1", "I2", "SP1", "SP2", "F1", "F2", "N1", "B1", "P1", "T1", "G1"]
TRAIN = ["2019/2020", "2020/2021", "2021/2022", "2022/2023"]
TEST = ["2023/2024", "2024/2025"]
G = 11  # 0..10 gol
K = np.arange(G)
LF = np.array([lgamma(k + 1) for k in K])


def golden(f, lo, hi, tol=1e-4):
    """Tek değişkenli sınırlı en küçükleme (altın oran araması)."""
    g = (5 ** 0.5 - 1) / 2
    a, b = lo, hi
    c, d = b - g * (b - a), a + g * (b - a)
    fc, fd = f(c), f(d)
    while b - a > tol * max(1.0, abs(a) + abs(b)):
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - g * (b - a); fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (b - a); fd = f(d)
    return (a + b) / 2


def pois(lam):  # (n,) -> (n,G)
    lam = np.asarray(lam)[:, None]
    return np.exp(K[None, :] * np.log(lam) - lam - LF[None, :])


def negbin(mu, r):
    mu = np.asarray(mu)[:, None]
    lg = np.array([lgamma(k + r) - lgamma(r) - lgamma(k + 1) for k in K])
    return np.exp(lg[None, :] + r * np.log(r / (r + mu)) + K[None, :] * np.log(mu / (r + mu)))


def norm(M):
    return M / M.sum(axis=(1, 2), keepdims=True)


def m_pois(lh, la, _=None):
    return norm(pois(lh)[:, :, None] * pois(la)[:, None, :])


def m_dc(lh, la, rho):
    M = pois(lh)[:, :, None] * pois(la)[:, None, :]
    M[:, 0, 0] *= 1 - lh * la * rho
    M[:, 0, 1] *= 1 + lh * rho
    M[:, 1, 0] *= 1 + la * rho
    M[:, 1, 1] *= 1 - rho
    return norm(np.clip(M, 1e-12, None))


def m_bp(lh, la, l3):
    l3v = np.minimum(l3, 0.95 * np.minimum(lh, la))
    p1, p2, p3 = pois(lh - l3v), pois(la - l3v), pois(l3v)
    M = np.zeros((len(lh), G, G))
    for k in range(G):  # X = Y1 + Y3, Y = Y2 + Y3
        M[:, k:, k:] += p3[:, k, None, None] * p1[:, :G - k, None] * p2[:, None, :G - k]
    return norm(M)


def m_nb(lh, la, r):
    return norm(negbin(lh, r)[:, :, None] * negbin(la, r)[:, None, :])


def m_di(lh, la, d):
    M = pois(lh)[:, :, None] * pois(la)[:, None, :]
    M[:, K, K] *= 1 + d
    return norm(M)


def m_dcs(lh, la, par):
    rho, s = par
    return m_dc(lh * s, la * s, rho)


MODELS = {"P": (m_pois, None), "DC": (m_dc, (-0.25, 0.25)), "BP": (m_bp, (0.0, 0.4)), "NB": (m_nb, (2.0, 200.0)), "DI": (m_di, (-0.3, 0.6))}


def cell_ll(M, hg, ag):
    i = np.arange(len(hg))
    return -np.log(np.clip(M[i, np.minimum(hg, G - 1), np.minimum(ag, G - 1)], 1e-12, 1))


def lambdas() -> pd.DataFrame:
    cache = os.path.join(CACHE, "score_models_lambdas.csv")  # git dışı ara kayıt
    if os.path.exists(cache):
        return pd.read_csv(cache)
    rows = []
    for div in DIVS:
        part = os.path.join(CACHE, f"score_lambdas_{div}.csv")  # lig başına ara kayıt (git dışı): kesintide kaldığı yerden
        if os.path.exists(part):
            rows.append(pd.read_csv(part)); print(div, "önbellekten", flush=True)
            continue
        df = normalize(development(load(div)))
        pl = df[(df.match_status == "oynandı") & df.season.isin(TRAIN + TEST)]
        try:
            f = VERSIONS["v5"].featurize(df, pl.match_id.tolist())
        except (OverflowError, ValueError) as e:  # sayısal taşma veren lig atlanır ve raporlanır
            print(div, "atlandı:", e, flush=True)
            continue
        x = pl.set_index("match_id").join(f[["lambda_home", "lambda_away"]])
        x = x[np.isfinite(x.lambda_home) & np.isfinite(x.lambda_away)]
        r = pd.DataFrame({"lig": div, "sezon": x.season, "hafta": x.kickoff.dt.strftime("%G-%V"), "lh": x.lambda_home, "la": x.lambda_away,
                          "hg": x.home_goals.astype(int), "ag": x.away_goals.astype(int)})
        r.to_csv(part, index=False)
        rows.append(r)
        print(div, len(x), flush=True)
    R = pd.concat(rows, ignore_index=True)
    R.to_csv(cache, index=False)
    return R


def fit(name, tr):
    fn, bounds = MODELS[name]
    if bounds is None:
        return None
    lh, la, hg, ag = tr.lh.values, tr.la.values, tr.hg.values, tr.ag.values
    return float(golden(lambda p: cell_ll(fn(lh, la, p), hg, ag).mean(), *bounds))


def fit_dcs(tr, rho):
    lh, la, hg, ag = tr.lh.values, tr.la.values, tr.hg.values, tr.ag.values
    s = float(golden(lambda s: cell_ll(m_dcs(lh, la, (rho, s)), hg, ag).mean(), 0.85, 1.15))
    return (rho, s)


def block_ci(d, blocks, n=2000, seed=3):
    rng = np.random.default_rng(seed)
    u, inv = np.unique(blocks, return_inverse=True)
    S, C = np.bincount(inv, d), np.bincount(inv)
    bs = []
    for _ in range(n):
        k = rng.integers(0, len(u), len(u))
        bs.append(S[k].sum() / C[k].sum())
    return [round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)]


def metrics(M, te):
    hg, ag = te.hg.values, te.ag.values
    n = len(hg)
    flat = M.reshape(n, -1)
    order = np.argsort(-flat, axis=1)[:, :3]
    real = np.minimum(hg, G - 1) * G + np.minimum(ag, G - 1)
    top1 = order[:, 0] == real
    top3 = (order == real[:, None]).any(1)
    p1 = flat[np.arange(n), order[:, 0]]
    p3 = np.take_along_axis(flat, order, 1).sum(1)
    tot = np.add.outer(K, K)
    pdraw = M[:, K, K].sum(1)
    low = (M * (tot <= 1)).sum((1, 2))
    high = (M * (tot >= 5)).sum((1, 2))
    p00 = M[:, 0, 0]
    phome = np.tril(np.ones((G, G)), -1)
    ph = (M * phome).sum((1, 2))
    # skor hücresi kalibrasyonu: 0..5 x 0..5 hücrelerinin olasılıkları ile gerçekleşme (ECE, 10 dilim)
    cells = M[:, :6, :6].reshape(n, -1)
    yc = np.zeros_like(cells)
    ok = (hg < 6) & (ag < 6)
    yc[np.where(ok)[0], (hg * 6 + ag)[ok]] = 1
    pc, yc = cells.ravel(), yc.ravel()
    bins = np.quantile(pc, np.linspace(0, 1, 11))
    idx = np.clip(np.searchsorted(bins, pc, side="right") - 1, 0, 9)
    ece = float(sum(abs(pc[idx == b].mean() - yc[idx == b].mean()) * (idx == b).mean() for b in range(10) if (idx == b).any()))
    return {"tam_skor_log_loss": round(float(cell_ll(M, hg, ag).mean()), 4),
            "en_olası_skor_isabeti": round(float(top1.mean()), 4), "en_olası_skor_ort_olasılık": round(float(p1.mean()), 4),
            "ilk3_kapsama": round(float(top3.mean()), 4), "ilk3_ort_olasılık": round(float(p3.mean()), 4),
            "beraberlik(beklenen/gerçek)": [round(float(pdraw.mean()), 4), round(float((hg == ag).mean()), 4)],
            "0-0(beklenen/gerçek)": [round(float(p00.mean()), 4), round(float(((hg == 0) & (ag == 0)).mean()), 4)],
            "en_fazla_1_gol(beklenen/gerçek)": [round(float(low.mean()), 4), round(float((hg + ag <= 1).mean()), 4)],
            "5+_gol(beklenen/gerçek)": [round(float(high.mean()), 4), round(float((hg + ag >= 5).mean()), 4)],
            "ev_galibiyeti(beklenen/gerçek)": [round(float(ph.mean()), 4), round(float((hg > ag).mean()), 4)],
            "skor_hücresi_ECE": round(ece, 5)}


def main():
    R = lambdas()
    tr, te = R[R.sezon.isin(TRAIN)], R[R.sezon.isin(TEST)]
    pars = {k: fit(k, tr) for k in MODELS}
    pars["DCs"] = fit_dcs(tr, pars["DC"])
    Ms = {k: MODELS[k][0](te.lh.values, te.la.values, pars[k]) for k in MODELS}
    Ms["DCs"] = m_dcs(te.lh.values, te.la.values, pars["DCs"])
    blocks = (te.lig + te.hafta).to_numpy()
    base = cell_ll(Ms["P"], te.hg.values, te.ag.values)
    out = {"eğitim_maçı": int(len(tr)), "test_maçı": int(len(te)), "parametreler(eğitim)": pars, "modeller": {}}
    for k, M in Ms.items():
        m = metrics(M, te)
        if k != "P":
            d = cell_ll(M, te.hg.values, te.ag.values) - base
            ci = block_ci(d, blocks)
            m["Poisson'a_göre_log_loss_farkı"] = round(float(d.mean()), 4)
            m["%95"] = ci
            m["karar"] = "daha iyi" if ci[1] < 0 and d.mean() <= -0.002 else "belirsiz / fark yok"
        out["modeller"][k] = m
    # Lig gruplarına göre DC − P (tutarlılık)
    out["lige_göre_DC_eksi_P"] = {}
    for div in DIVS:
        s = (te.lig == div).values
        if s.sum():
            out["lige_göre_DC_eksi_P"][div] = round(float((cell_ll(Ms["DC"][s], te.hg.values[s], te.ag.values[s]) - base[s]).mean()), 4)
    # Ev avantajı: λ oranının gerçekleşen ev/deplasman golüne uyumu
    out["ev_avantajı"] = {"beklenen_ev_golü": round(float(te.lh.mean()), 3), "gerçek_ev_golü": round(float(te.hg.mean()), 3),
                          "beklenen_dep_golü": round(float(te.la.mean()), 3), "gerçek_dep_golü": round(float(te.ag.mean()), 3)}
    # Tam skor isabetinin doğal tavanı: en iyi modelde bile en olası skorun ort. olasılığı
    json.dump(out, open(os.path.join(HERE, "results", "score_models.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    o = main()
    print(json.dumps({k: v for k, v in o.items() if k != "lige_göre_DC_eksi_P"}, ensure_ascii=False, indent=1))
    print(o["lige_göre_DC_eksi_P"])
