"""Seçenek türü doğrulaması — bültende hangi sonuç türlerinin yayınlanabileceğine bu çalışma karar verir.

GELİŞTİRME verisi (mühürlü sezonlar ve sonrası dışlı), 21 lig, ileriye doğru test: her test sezonu yalnızca önceki
sezonlarla kurulan modelle tahmin edilir. Modeller sabittir (test verisinde ayar yapılmaz):
  * 1X2 ve çifte şans: ligde yürürlükteki sürüm (v8 beş büyük ligde, diğerlerinde v1)
  * gol hedefleri: v5 λ'ları + futbol_lab.markets.joint (ilk yarı payı eğitim sezonlarından)
  * korner ve kart: takımların son 10 maçlık lehte/aleyhte ortalamaları + negatif binom (dağılım eğitimden)
Bir tür "doğrulandı" sayılır ancak: (1) log-loss, lig/sezon taban sıklığından anlamlı iyi (aralığın üst ucu < 0) VE
(2) beklenen kalibrasyon hatası (ECE) ≤ 0.03. Aksi halde bültende OLASILIK GÖSTERİLMEZ.
Yüksek olasılık dilimlerinde (%60–70, %70–80, %80–90, %90+) gerçekleşme sıklığı ayrıca raporlanır.
Skor: Poisson ve Dixon–Coles (ρ eğitim sezonlarından) birinci skor isabeti, ilk üç kapsama ve log-loss ile karşılaştırılır."""
from __future__ import annotations

import json
import os
import sys
from math import lgamma

import numpy as np
import pandas as pd

from data import load
from devdata import development
from futbol_lab.evaluation import compare
from futbol_lab.markets import dixon_coles, fit_rho, joint
from futbol_lab.schema import normalize
from futbol_lab.versions import VERSIONS, incumbent_for

HERE = os.path.dirname(os.path.abspath(__file__))
DIVS = ["T1", "E0", "SP1", "I1", "D1", "F1", "E1", "SP2", "I2", "D2", "F2", "E2", "E3", "SC0", "SC1", "SC2", "SC3", "B1", "N1", "P1", "G1"]
TESTS = ["2022/2023", "2023/2024", "2024/2025"]
CORNER_LINES, CARD_LINES = (8.5, 9.5, 10.5, 11.5), (2.5, 3.5, 4.5, 5.5)


def nb_sf(line, mu, r):
    """P(X > line) negatif binom (ortalama mu, şekil r)."""
    k = np.arange(0, int(line) + 1)
    p = r / (r + mu)
    logpmf = np.array([lgamma(x + r) - lgamma(r) - lgamma(x + 1) for x in k]) + r * np.log(p) + k * np.log(1 - p)
    return float(1 - np.exp(logpmf).sum())


def rolling_rates(played, hcol, acol, n=10):
    hist, rate = {}, {}
    for r in played.itertuples():
        day = r.kickoff.floor("D")
        for t, side in ((r.home_team, "h"), (r.away_team, "a")):
            h = [v for d, v in hist.get(t, []) if d < day][-n:]
            rate[(r.match_id, side)] = (np.mean([v[0] for v in h]), np.mean([v[1] for v in h])) if len(h) >= 4 else (np.nan, np.nan)
        hv, av = getattr(r, hcol), getattr(r, acol)
        if pd.notna(hv) and pd.notna(av):
            hist.setdefault(r.home_team, []).append((day, (hv, av)))
            hist.setdefault(r.away_team, []).append((day, (av, hv)))
    return rate


def fit_r(mu, y):
    best, br = -np.inf, 10.0
    for r in [2, 3, 5, 8, 12, 20, 35, 60, 100, 1000]:
        p = r / (r + mu)
        ll = np.sum([lgamma(a + r) - lgamma(r) - lgamma(a + 1) for a in y]) + np.sum(r * np.log(p) + y * np.log(1 - p))
        if ll > best:
            best, br = ll, r
    return br


def league_rows(div):
    df = normalize(development(load(div)))
    played = df[df["match_status"] == "oynandı"].sort_values("kickoff").reset_index(drop=True)
    inc = incumbent_for(played["league"].iloc[0])
    corner = rolling_rates(played, "home_corners", "away_corners") if played["home_corners"].notna().mean() > 0.8 else None
    card = rolling_rates(played, "home_yellow", "away_yellow") if played["home_yellow"].notna().mean() > 0.8 else None
    rows, score_rows = [], []
    for s in [t for t in TESTS if t in set(played["season"])]:
        test = played[played["season"] == s]
        train_ids = played.loc[played["season"] < s, "match_id"].tolist()
        if len(train_ids) < 500:
            continue
        ids = test["match_id"].tolist()
        f5 = VERSIONS["v5"].featurize(df, ids)
        fi = f5 if inc == "v5" else VERSIONS[inc].featurize(df, ids)
        VERSIONS[inc].fit(fi, train_ids)
        p1x2 = VERSIONS[inc].predict(fi, ids)
        tr = played[played["season"] < s]
        f_first = float(tr["ht_home_goals"].sum() + tr["ht_away_goals"].sum()) / float(tr["home_goals"].sum() + tr["away_goals"].sum())
        # ρ ve korner/kart dağılım parametresi yalnızca eğitim (önceki sezon) maçlarından
        prev = played[played["season"] == sorted(set(tr["season"]))[-1]]
        fprev = VERSIONS["v5"].featurize(df, prev["match_id"].tolist())
        okp = fprev.loc[prev["match_id"], "lambda_home"].notna().to_numpy()
        rho = fit_rho(list(zip(fprev.loc[prev["match_id"], "lambda_home"][okp], fprev.loc[prev["match_id"], "lambda_away"][okp])),
                      list(zip(prev["home_goals"].astype(int)[okp], prev["away_goals"].astype(int)[okp])))
        disp = {}
        for name, rate, hc, ac in (("korner", corner, "home_corners", "away_corners"), ("kart", card, "home_yellow", "away_yellow")):
            if rate is None:
                continue
            mu = np.array([(rate[(m, "h")][0] + rate[(m, "a")][1]) / 2 + (rate[(m, "a")][0] + rate[(m, "h")][1]) / 2 for m in prev["match_id"]])
            yv = (prev[hc] + prev[ac]).to_numpy(float)
            k = np.isfinite(mu) & np.isfinite(yv)
            disp[name] = fit_r(mu[k], yv[k]) if k.sum() > 100 else 10.0
        for i, r in enumerate(test.itertuples()):
            lh, la = f5.at[r.match_id, "lambda_home"], f5.at[r.match_id, "lambda_away"]
            if not (np.isfinite(lh) and np.isfinite(la)) or pd.isna(r.ht_home_goals) or not np.isfinite(p1x2[i]).all():
                continue
            j = joint(lh, la, f_first)
            hg, ag, h1, a1 = int(r.home_goals), int(r.away_goals), int(r.ht_home_goals), int(r.ht_away_goals)
            P = {}
            ph, pd_, pa = p1x2[i]
            P.update({"MS 1": (ph, hg > ag), "MS X": (pd_, hg == ag), "MS 2": (pa, hg < ag),
                      "ÇŞ 1X": (ph + pd_, hg >= ag), "ÇŞ 12": (ph + pa, hg != ag), "ÇŞ X2": (pd_ + pa, hg <= ag),
                      "KG Var": (j["karşılıklı_gol"], hg > 0 and ag > 0), "KG Yok": (1 - j["karşılıklı_gol"], not (hg > 0 and ag > 0))})
            for k_ in range(5):
                u = j["üst"][f"{k_}.5"]
                P[f"{k_},5 Üst"] = (u, hg + ag > k_)
                P[f"{k_},5 Alt"] = (1 - u, hg + ag <= k_)
            iy = j["ilk_yarı"]
            P.update({"İY 1": (iy[0], h1 > a1), "İY X": (iy[1], h1 == a1), "İY 2": (iy[2], h1 < a1)})
            h1m = j["ilk_yarı_skor"]
            ii, jj = np.indices(h1m.shape)
            t1 = np.bincount((ii + jj).ravel(), weights=h1m.ravel())
            l2h, l2a = lh * (1 - f_first), la * (1 - f_first)
            t2 = np.exp(-(l2h + l2a)) * np.array([(l2h + l2a) ** k / np.exp(lgamma(k + 1)) for k in range(12)])
            for k_ in (0, 1):
                P[f"İY {k_},5 Üst"] = (float(t1[k_ + 1:].sum()), h1 + a1 > k_)
                P[f"2Y {k_},5 Üst"] = (float(1 - t2[: k_ + 1].sum()), (hg - h1) + (ag - a1) > k_)
            sk = j["skor"]
            for k_ in (0, 1):
                P[f"Ev {k_},5 Üst"] = (float(sk[k_ + 1:, :].sum()), hg > k_)
                P[f"Dep {k_},5 Üst"] = (float(sk[:, k_ + 1:].sum()), ag > k_)
            for name, rate, hc, ac, lines in (("Korner", corner, "home_corners", "away_corners", CORNER_LINES), ("Kart", card, "home_yellow", "away_yellow", CARD_LINES)):
                if rate is None or pd.isna(getattr(r, hc)):
                    continue
                mu = (rate[(r.match_id, "h")][0] + rate[(r.match_id, "a")][1]) / 2 + (rate[(r.match_id, "a")][0] + rate[(r.match_id, "h")][1]) / 2
                if not np.isfinite(mu):
                    continue
                tot = getattr(r, hc) + getattr(r, ac)
                for ln in lines:
                    u = nb_sf(ln, mu, disp[name.lower()])
                    P[f"{name} {str(ln).replace('.', ',')} Üst"] = (u, tot > ln)
                    P[f"{name} {str(ln).replace('.', ',')} Alt"] = (1 - u, tot <= ln)
            for sel, (p, y) in P.items():
                rows.append((div, s, r.kickoff.strftime("%G-%V"), sel, float(p), int(bool(y))))
            pois = sk[:7, :7] / sk[:7, :7].sum()
            dc = dixon_coles(lh, la, rho)[:7, :7]
            dc = dc / dc.sum()
            score_rows.append((div, s, min(hg, 6), min(ag, 6), pois.ravel(), dc.ravel(), rho))
        print(div, s, len(rows), flush=True)
    return rows, score_rows


def ece(p, y, bins=10):
    b = np.minimum((p * bins).astype(int), bins - 1)
    return float(sum(abs(p[b == k].mean() - y[b == k].mean()) * (b == k).mean() for k in range(bins) if (b == k).any()))


def main():
    divs = sys.argv[1:] or DIVS
    all_rows, all_scores = [], []
    for d in divs:
        try:
            r, s = league_rows(d)
        except Exception as e:  # noqa: BLE001
            print("ATLANDI", d, e, flush=True)
            continue
        all_rows += r; all_scores += s
    R = pd.DataFrame(all_rows, columns=["lig", "sezon", "hafta", "seçenek", "p", "y"])
    R.to_parquet(os.path.join("/tmp", "selection_rows.parquet")) if False else None
    out = {"not": __doc__.strip(), "ligler": sorted(R["lig"].unique().tolist()), "test_sezonları": TESTS, "türler": {}}
    for sel, g in R.groupby("seçenek"):
        # taban: aynı ligde önceki test sezonlarındaki sıklık yoksa tüm eğitim sıklığı yerine lig-genel sıklık (iyimser taban)
        base = g.groupby("lig")["y"].transform("mean").to_numpy()
        p, y = np.clip(g["p"].to_numpy(), 1e-6, 1 - 1e-6), g["y"].to_numpy()
        ll = -(y * np.log(p) + (1 - y) * np.log(1 - p))
        bl = -(y * np.log(np.clip(base, 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - base, 1e-6, 1)))
        c = compare(bl, ll, 0.0, "log-loss", blocks=(g["lig"] + g["hafta"]).to_numpy(), n_boot=1000)
        e = ece(p, y)
        bands = {}
        for lo, hi in ((0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.01)):
            k = (p >= lo) & (p < hi)
            if k.sum():
                bands[f"%{int(lo * 100)}–{min(int(hi * 100), 100)}"] = {"n": int(k.sum()), "ort_olasılık": round(float(p[k].mean()), 3), "gerçekleşme": round(float(y[k].mean()), 3)}
        ok = c.ci_high < 0 and e <= 0.03
        out["türler"][sel] = {"n": int(len(g)), "log_loss": round(float(ll.mean()), 4), "taban_log_loss(lig sıklığı, iyimser)": round(float(bl.mean()), 4),
                              "fark": round(c.diff, 4), "aralık": [round(c.ci_low, 4), round(c.ci_high, 4)], "ECE": round(e, 4),
                              "yüksek_olasılık_dilimleri": bands, "durum": "doğrulandı" if ok else "doğrulanmadı",
                              "lig_ECE": {lg: round(ece(np.clip(gg["p"].to_numpy(), 0, 1), gg["y"].to_numpy()), 3) for lg, gg in g.groupby("lig") if len(gg) > 300}}
    # skor modelleri
    S = all_scores
    yidx = np.array([h * 7 + a for _, _, h, a, _, _, _ in S])
    res = {}
    for name, k in (("Poisson", 4), ("Dixon-Coles", 5)):
        M = np.array([row[k] for row in S])
        pr = M[np.arange(len(S)), yidx]
        top = np.argsort(-M, 1)
        res[name] = {"maç": len(S), "birinci_skor_isabeti": round(float((top[:, 0] == yidx).mean()), 4),
                     "ilk_üç_kapsama": round(float((top[:, :3] == yidx[:, None]).any(1).mean()), 4),
                     "ilk_üç_olasılık_toplamı_ort": round(float(np.take_along_axis(M, top[:, :3], 1).sum(1).mean()), 4),
                     "en_olası_skor_ort_olasılık": round(float(M.max(1).mean()), 4),
                     "log_loss": round(float(-np.log(np.clip(pr, 1e-9, 1)).mean()), 4), "_ll": -np.log(np.clip(pr, 1e-9, 1))}
    c = compare(res["Poisson"].pop("_ll"), res["Dixon-Coles"].pop("_ll"), 0.0, "log-loss", n_boot=1000)
    res["Dixon-Coles_eksi_Poisson"] = {"fark": round(c.diff, 5), "aralık": [round(c.ci_low, 5), round(c.ci_high, 5)]}
    res["ρ(lig-sezon ortalaması)"] = round(float(np.mean([row[6] for row in S])), 3)
    res["seçilen"] = "Dixon-Coles" if c.ci_high < 0 else "Poisson"
    out["skor_modelleri"] = res
    json.dump(out, open(os.path.join(HERE, "results", "selection_validation.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: (v["durum"], v["fark"], v["ECE"]) for k, v in out["türler"].items()}, ensure_ascii=False))
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
