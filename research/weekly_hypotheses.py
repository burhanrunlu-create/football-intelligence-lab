"""Haftalık hata araştırması (14.12.2026): kör testteki tekrarlayan yanılgılardan türetilen H20–H22,
YALNIZCA geliştirme verisinde (21 lig, 2021/22–2024/25; tablo: research/weekly_table.py).

Ayar gerektiren her şey (karışım ağırlığı, büzme hedefi, lojistik katsayılar) yalnızca DEĞERLENDİRİLEN SEZONDAN ÖNCEKİ
sezonlarda seçilir (kayan başlangıç): 2022/23 ← 2021/22; 2023/24 ← 2021/22–2022/23; 2024/25 ← 2021/22–2023/24.
Normalizasyon (L = önceki sezon lig ortalaması) maç öncesi bilinen değerdir. Değerlendirilen sezonlar: 2022/23–2024/25.

Hipotezler
* H20 (H17'nin geliştirme sınaması): model piyasadan >5 puan iyimser olduğunda fazla iyimserdir; model olasılıklarını
  piyasaya log-doğrusal karışımla çekmek (ağırlık önceki sezonlarda seçilir) 1X2 RPS'i ve 2,5 alt/üst log-loss'unu iyileştirir.
* H21 (H18 + H19c): v5g'nin toplam gol büzme hedefi (önceki sezon lig ortalaması) yerine sezon içi lig ortalamasını
  (önceki sezonla n/(n+k) karışımı) kullanmak 2,5 alt/üst log-loss'unu iyileştirir; v5g'nin Aralık ayında gol eğilimi vardır.
* H22 (H19a,b): ev sahibinin iç sahadaki / deplasmanın dış sahadaki maç başı toplam golü ve iki takımın son 5 maç toplam golü,
  yalnızca yeniden kalibre edilmiş v5g'ye (M0) göre 2,5 alt/üst log-loss'una ek bilgi katar.

Önceden belirlenen karar kuralı (sonuçlardan ÖNCE yazıldı): bir aday "geliştirmede açık ve tutarlı iyileşme" sayılır ancak
(1) BH q < 0,05 (11 testlik birincil aile), (2) üç değerlendirme sezonunun üçünde de yön iyileşme, (3) üç lig grubundan
(beş büyük, ikinci ligler, diğerleri) en az ikisinde iyileşme ve (4) pratik büyüklük: 1X2 RPS ≥ 0,0005 ya da alt/üst
log-loss ≥ 0,001 iyileşme ise. Yalnızca bu durumda ön kayıt yazılıp mühürlü set açılması düşünülür.
Piyasa oranını girdi olarak kullanan adaylar (H20) Z5 gereği tarihsel kilitli sette doğrulanamaz (tarihsel oranların
kayıt zamanı yok); bunlar yalnızca ileriye dönük günlükte (odds_known_by kayıtlı) gölge model olarak sınanabilir.
Çıktı: research/results/weekly_2026_12_14.json"""
import json
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TABLE = os.path.join(ROOT, "data", "raw", "weekly_table.csv")
EVAL = ["2022/2023", "2023/2024", "2024/2025"]
BIG5 = {"E0", "SP1", "I1", "D1", "F1"}
SECOND = {"E1", "SP2", "I2", "D2", "F2", "E2", "E3", "SC1", "SC2", "SC3"}
GROUPS = {"beş büyük lig": BIG5, "ikinci/alt ligler": SECOND}
N_BOOT = 4000
rng = np.random.default_rng(20261214)


def group_of(div):
    return next((g for g, s in GROUPS.items() if div in s), "diğer (T1, SC0, B1, N1, P1, G1)")


def p_over(lam):
    return 1 - np.exp(-lam) * (1 + lam + lam ** 2 / 2)


def ll_bin(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def rps3(P, yi):
    Y = np.eye(3)[yi]
    c = np.cumsum(P, 1) - np.cumsum(Y, 1)
    return (c[:, :2] ** 2).sum(1) / 2


def ll3(P, yi):
    return -np.log(np.clip(P[np.arange(len(yi)), yi], 1e-9, 1))


def boot(d, blocks):
    """Hafta bloklu bootstrap: ortalama, %90 aralık, iki yönlü p."""
    d = np.asarray(d, float); blocks = np.asarray(blocks)
    uniq, inv = np.unique(blocks, return_inverse=True)
    sums, cnts = np.bincount(inv, d), np.bincount(inv)
    pick = rng.integers(0, len(uniq), (N_BOOT, len(uniq)))
    b = sums[pick].sum(1) / cnts[pick].sum(1)
    m = float(d.mean())
    # p: merkezlenmiş bootstrap dağılımında |ortalama|'dan uç olma oranı
    p = float(((np.abs(b - b.mean()) >= abs(m)).sum() + 1) / (N_BOOT + 1))
    return {"fark": round(m, 5), "%90": [round(float(np.quantile(b, .05)), 5), round(float(np.quantile(b, .95)), 5)], "p": round(p, 4), "n": int(len(d))}


def bh(ps):
    ps = np.asarray(ps); m = len(ps); o = np.argsort(ps); q = np.empty(m); prev = 1.0
    for rank, i in reversed(list(enumerate(o, 1))):
        prev = min(prev, ps[i] * m / rank); q[i] = prev
    return q


def breakdown(T, d):
    """Sezon ve lig grubu kırılımı (betimleyici) + lig bazında iyileşme sayısı."""
    s = {k: round(float(d[T.sezon == k].mean()), 5) for k in EVAL}
    g = {k: round(float(d[T.grup == k].mean()), 5) for k in sorted(T.grup.unique())}
    lg = pd.Series(d).groupby(T["div"].to_numpy()).mean()
    return {"sezon": s, "lig_grubu": g, "iyileşen_lig": f"{int((lg < 0).sum())}/{len(lg)}"}


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def fit_logistic(X, y, l2=1e-3, iters=50):
    X = np.column_stack([np.ones(len(X)), X]); w = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ w))
        g = X.T @ (p - y) + l2 * np.r_[0, w[1:]]
        H = (X * (p * (1 - p))[:, None]).T @ X + l2 * np.diag(np.r_[0, np.ones(len(w) - 1)])
        step = np.linalg.solve(H, g); w -= step
        if np.abs(step).max() < 1e-8:
            break
    return w


def pred_logistic(w, X):
    return 1 / (1 + np.exp(-(np.column_stack([np.ones(len(X)), X]) @ w)))


def rolling(T, fn_fit, fn_pred):
    """Her değerlendirme sezonu için yalnızca önceki sezonlarda ayarla, o sezonda tahmin et."""
    out = np.full(len(T), np.nan); params = {}
    for s in EVAL:
        tr, te = (T.sezon < s).to_numpy(), (T.sezon == s).to_numpy()
        prm = fn_fit(T[tr]); params[s] = prm
        out[te] = fn_pred(T[te], prm)
    return out, params


def main():
    T = pd.read_csv(TABLE)
    assert T.sezon.max() <= "2024/2025", "geliştirme dışı sezon"
    T = T.dropna(subset=["oh", "od", "oa", "o_üst", "o_alt"]).reset_index(drop=True)
    T["grup"] = T["div"].map(group_of)
    inv = 1 / T[["oh", "od", "oa"]].to_numpy(float); T[["m1", "mx", "m2"]] = inv / inv.sum(1, keepdims=True)
    io = 1 / T[["o_üst", "o_alt"]].to_numpy(float); T["m_üst"] = io[:, 0] / io.sum(1)
    T["y3"] = np.select([T.hg > T.ag, T.hg == T.ag], [0, 1], 2)
    T["y_üst"] = ((T.hg + T.ag) > 2.5).astype(int)
    T["v5g_λ"] = 0.5 * (T.lh + T.la) + 0.5 * T["L_önceki"]
    T["p_üst"] = p_over(T["v5g_λ"])
    A = T.copy()                                   # 2021/22 dahil (ayar için)
    E = T[T.sezon.isin(EVAL)].reset_index(drop=True)
    eidx = A.sezon.isin(EVAL).to_numpy()
    blocks = E.hafta.to_numpy()
    PM, PK = E[["p1", "px", "p2"]].to_numpy(), E[["m1", "mx", "m2"]].to_numpy()
    res, prim = {}, []

    # ---------- H20a: piyasadan >5 puan iyimser seçenekler (H17) ----------
    sel = []
    for k, (pm, pk) in enumerate([("p1", "m1"), ("px", "mx"), ("p2", "m2")]):
        sel.append(pd.DataFrame({"tür": "1X2", "p": E[pm], "q": E[pk], "y": (E.y3 == k).astype(int), "h": E.hafta, "sezon": E.sezon, "grup": E.grup, "div": E["div"]}))
    for side in ("üst", "alt"):
        p = E.p_üst if side == "üst" else 1 - E.p_üst; q = E.m_üst if side == "üst" else 1 - E.m_üst
        y = E.y_üst if side == "üst" else 1 - E.y_üst
        sel.append(pd.DataFrame({"tür": "2,5 alt/üst", "p": p, "q": q, "y": y, "h": E.hafta, "sezon": E.sezon, "grup": E.grup, "div": E["div"]}))
    S = pd.concat(sel, ignore_index=True)
    h20a = {}
    for tur in ("1X2", "2,5 alt/üst"):
        g = S[(S.tür == tur) & (S.p - S.q > 0.05)]
        b = boot((g.p - g.y).to_numpy(), g.h.to_numpy())
        gap = float((g.p - g.q).mean()); real = float((g.y - g.q).mean())
        h20a[tur] = {"seçenek": int(len(g)), "model_ort": round(float(g.p.mean()), 4), "piyasa_ort": round(float(g.q.mean()), 4),
                     "gerçekleşme": round(float(g.y.mean()), 4), "model_iyimserliği(p−y)": b,
                     "piyasa_sapması(q−y)": round(float((g.q - g.y).mean()), 4),
                     "modelin_haklı_çıktığı_pay": round(real / gap, 3),
                     "sezon(p−y)": {s: round(float((g.p - g.y)[g.sezon == s].mean()), 4) for s in EVAL},
                     "lig_grubu(p−y)": {k: round(float((g.p - g.y)[g.grup == k].mean()), 4) for k in sorted(g.grup.unique())}}
        prim.append((f"H20a {tur}: >5 puan iyimser seçeneklerde model fazla iyimser", b["p"], b["fark"] > 0))
    res["H20a_piyasadan_iyimser"] = h20a

    # ---------- H20b: log-doğrusal model–piyasa karışımı ----------
    grid = np.round(np.arange(0, 1.01, 0.05), 2)

    def mix3(D, a):
        L = a * np.log(np.clip(D[["p1", "px", "p2"]].to_numpy(), 1e-9, 1)) + (1 - a) * np.log(D[["m1", "mx", "m2"]].to_numpy())
        P = np.exp(L); return P / P.sum(1, keepdims=True)

    def mix2(D, a):
        lo = a * logit(D.p_üst.to_numpy()) + (1 - a) * logit(D.m_üst.to_numpy())
        return 1 / (1 + np.exp(-lo))

    a3 = {s: float(grid[np.argmin([rps3(mix3(A[A.sezon < s], a), A[A.sezon < s].y3.to_numpy()).mean() for a in grid])]) for s in EVAL}
    a2 = {s: float(grid[np.argmin([ll_bin(mix2(A[A.sezon < s], a), A[A.sezon < s].y_üst.to_numpy()).mean() for a in grid])]) for s in EVAL}
    PB = np.vstack([mix3(E[E.sezon == s], a3[s]) for s in EVAL]); order = np.concatenate([np.where(E.sezon == s)[0] for s in EVAL])
    PBf = np.empty_like(PB); PBf[order] = PB
    pb2 = np.empty(len(E)); [pb2.__setitem__(E.sezon == s, mix2(E[E.sezon == s], a2[s])) for s in EVAL]
    y3, yo = E.y3.to_numpy(), E.y_üst.to_numpy()
    r_mod, r_mkt, r_bl = rps3(PM, y3), rps3(PK, y3), rps3(PBf, y3)
    l_mod, l_mkt, l_bl = ll_bin(E.p_üst.to_numpy(), yo), ll_bin(E.m_üst.to_numpy(), yo), ll_bin(pb2, yo)
    h20b = {"seçilen_model_ağırlığı_1X2": a3, "seçilen_model_ağırlığı_alt/üst": a2,
            "1X2_RPS": {"model": round(float(r_mod.mean()), 5), "piyasa": round(float(r_mkt.mean()), 5), "karışım": round(float(r_bl.mean()), 5)},
            "1X2_logloss": {"model": round(float(ll3(PM, y3).mean()), 5), "piyasa": round(float(ll3(PK, y3).mean()), 5), "karışım": round(float(ll3(PBf, y3).mean()), 5)},
            "alt/üst_logloss": {"model": round(float(l_mod.mean()), 5), "piyasa": round(float(l_mkt.mean()), 5), "karışım": round(float(l_bl.mean()), 5)}}
    for name, d, metric in [("karışım − model (1X2 RPS)", r_bl - r_mod, "1X2"), ("karışım − model (alt/üst log-loss)", l_bl - l_mod, "OU"),
                            ("karışım − piyasa (1X2 RPS)", r_bl - r_mkt, "1X2"), ("karışım − piyasa (alt/üst log-loss)", l_bl - l_mkt, "OU")]:
        h20b[name] = {**boot(d, blocks), **breakdown(E, d)}
        prim.append((f"H20b {name}", h20b[name]["p"], h20b[name]["fark"] < 0))
    res["H20b_model_piyasa_karışımı"] = h20b

    # ---------- H21: büzme hedefi = sezon içi lig ortalaması ----------
    W = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0]; K = [0, 30, 100, 300, None]

    def target(D, k):
        if k is None:
            return D["L_önceki"].to_numpy()
        n, c = D.lig_n.to_numpy(float), D.lig_ort_cari.fillna(0).to_numpy()
        return (n * c + k * D["L_önceki"].to_numpy()) / np.maximum(n + k, 1e-9)

    def p21(D, w, k):
        return p_over(w * (D.lh + D.la).to_numpy() + (1 - w) * target(D, k))

    def fit21(D):
        best = min(((w, k) for w in W for k in K), key=lambda wk: ll_bin(p21(D, *wk), D.y_üst.to_numpy()).mean())
        return best
    p_h21, prm21 = rolling(A, fit21, lambda D, wk: p21(D, *wk))
    p_h21 = p_h21[eidx]
    d21 = ll_bin(p_h21, yo) - l_mod
    res["H21_sezon_içi_hedef"] = {"seçilen(w,k)": {s: [w, "∞ (yalnız önceki sezon)" if k is None else k] for s, (w, k) in prm21.items()},
                                  "aday − v5g (alt/üst log-loss)": {**boot(d21, blocks), **breakdown(E, d21)},
                                  "aday − piyasa": round(float((ll_bin(p_h21, yo) - l_mkt).mean()), 5)}
    prim.append(("H21 sezon içi hedef − v5g (log-loss)", res["H21_sezon_içi_hedef"]["aday − v5g (alt/üst log-loss)"]["p"], d21.mean() < 0))
    # Ay etkisi (H18: Aralık): v5g ve piyasanın p − y ortalaması ay bazında
    ay = {}
    for m in [8, 9, 10, 11, 12, 1, 2, 3, 4, 5]:
        g = (E.ay == m).to_numpy()
        if g.sum() < 300:
            continue
        ay[str(m)] = {"n": int(g.sum()), "v5g(p−y)": round(float((E.p_üst - yo)[g].mean()), 4), "piyasa(q−y)": round(float((E.m_üst - yo)[g].mean()), 4),
                      "gerçek_üst": round(float(yo[g].mean()), 3)}
    dec = (E.ay == 12).to_numpy()
    bdec = boot((E.p_üst.to_numpy() - yo)[dec], blocks[dec])
    res["H21_ay_eğilimi"] = {"aylar": ay, "Aralık_v5g(p−y)": bdec,
                             "Aralık_sezon": {s: round(float((E.p_üst - yo)[dec & (E.sezon == s).to_numpy()].mean()), 4) for s in EVAL}}
    prim.append(("H21 Aralık'ta v5g 2,5 üstü düşük tahmin ediyor (p−y<0)", bdec["p"], bdec["fark"] < 0))

    # ---------- H22: mekâna özel gol ve son 5 maç golü (M0 = yalnız yeniden kalibrasyon) ----------
    def feats(D):
        L = D["L_önceki"].to_numpy()
        hv, av = D.ev_iç_top.to_numpy(), D.dep_dış_top.to_numpy()
        nh, na = D.ev_iç_n.to_numpy(float), D.dep_dış_n.to_numpy(float)
        ven = (np.nan_to_num(hv - L) * nh / (nh + 3) + np.nan_to_num(av - L) * na / (na + 3)) / 2
        l5 = (np.nan_to_num(D.son5_ev_top.to_numpy() - L) + np.nan_to_num(D.son5_dep_top.to_numpy() - L)) / 2
        return {"lp": logit(D.p_üst.to_numpy()), "mekân": ven, "son5": l5}
    specs = {"M0 (yeniden kalibrasyon)": ["lp"], "M1 (+mekân)": ["lp", "mekân"], "M2 (+son 5)": ["lp", "son5"], "M3 (+ikisi)": ["lp", "mekân", "son5"]}
    preds, coefs = {}, {}
    for nm, cols in specs.items():
        X = lambda D: np.column_stack([feats(D)[c] for c in cols])  # noqa: E731
        p, prm = rolling(A, lambda D: fit_logistic(X(D), D.y_üst.to_numpy()), lambda D, w: pred_logistic(w, X(D)))
        preds[nm] = p[eidx]; coefs[nm] = {s: [round(float(x), 4) for x in w] for s, w in prm.items()}
    l0 = ll_bin(preds["M0 (yeniden kalibrasyon)"], yo)
    h22 = {"katsayılar(sabit, logit v5g, ...)": coefs,
           "M0 − v5g": {**boot(l0 - l_mod, blocks), **breakdown(E, l0 - l_mod)}}
    for nm in ["M1 (+mekân)", "M2 (+son 5)", "M3 (+ikisi)"]:
        d = ll_bin(preds[nm], yo) - l0
        h22[f"{nm} − M0"] = {**boot(d, blocks), **breakdown(E, d), "aday − piyasa": round(float((ll_bin(preds[nm], yo) - l_mkt).mean()), 5)}
        prim.append((f"H22 {nm} − M0 (log-loss)", h22[f"{nm} − M0"]["p"], d.mean() < 0))
    res["H22_mekân_ve_son5"] = h22

    # ---------- BH + karar ----------
    q = bh([p for _, p, _ in prim])
    res["birincil_testler_BH"] = [{"test": n, "p": p, "BH_q": round(float(qq), 4), "yön_iyileşme/hipotez_yönünde": bool(good)} for (n, p, good), qq in zip(prim, q)]

    def verdict(block, thr):
        f, s, g = block["fark"], block["sezon"], block["lig_grubu"]
        return {"q<0,05": None, "3/3 sezon": all(v < 0 for v in s.values()), "≥2/3 lig grubu": sum(v < 0 for v in g.values()) >= 2,
                "pratik_büyüklük": -f >= thr}
    qmap = {r["test"]: r["BH_q"] for r in res["birincil_testler_BH"]}
    karar = {}
    for name, block, thr, key in [("H20b karışım (1X2)", h20b["karışım − model (1X2 RPS)"], 0.0005, "H20b karışım − model (1X2 RPS)"),
                                  ("H20b karışım (alt/üst)", h20b["karışım − model (alt/üst log-loss)"], 0.001, "H20b karışım − model (alt/üst log-loss)"),
                                  ("H21 sezon içi hedef", res["H21_sezon_içi_hedef"]["aday − v5g (alt/üst log-loss)"], 0.001, "H21 sezon içi hedef − v5g (log-loss)"),
                                  ("H22 M1 mekân", h22["M1 (+mekân) − M0"], 0.001, "H22 M1 (+mekân) − M0 (log-loss)"),
                                  ("H22 M2 son 5", h22["M2 (+son 5) − M0"], 0.001, "H22 M2 (+son 5) − M0 (log-loss)"),
                                  ("H22 M3 ikisi", h22["M3 (+ikisi) − M0"], 0.001, "H22 M3 (+ikisi) − M0 (log-loss)")]:
        v = verdict(block, thr); v["q<0,05"] = qmap[key] < 0.05 and block["fark"] < 0
        v["sonuç"] = "GELİŞTİRMEDE AÇIK VE TUTARLI İYİLEŞME" if all(v.values()) else "kural sağlanmadı"
        karar[name] = v
    res["karar_kuralı_sonuçları"] = karar
    res["veri"] = {"maç(değerlendirme)": int(len(E)), "maç(ayar için 2021/22 dahil)": int(len(A)), "lig": int(E["div"].nunique()),
                   "sezonlar": EVAL, "not": __doc__.strip()}
    json.dump(res, open(os.path.join(HERE, "results", "weekly_2026_12_14.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:12000])


if __name__ == "__main__":
    main()
