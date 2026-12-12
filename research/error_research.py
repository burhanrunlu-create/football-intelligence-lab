"""Otomatik hata araştırması (GELİŞTİRME verisi, ileriye doğru test sezonları 2021/22+; mühürlü veri dışlı).

Model: v8 adayı = ½(v1s + v5). "Başarısız tahmin" = maç RPS'i en kötü %20'de.
Her başarısızlığa (birden çok olabilir) etiket verilir; birincil etiket öncelik sırasıyla seçilir:
  1. veri_eksikliği   — takımlardan birinin bu sezon <5 geçmiş maçı veya şut verisi eksik
  2. olağan_dışı_olay — kırmızı kart veya şut/isabetli şut üretimiyle çelişen skor (maç sonrası bilgi)
  3. model_yanlılığı  — maç öncesi piyasa ile model belirgin ayrıştı (toplam değişim > 0.12) ve piyasa daha isabetliydi
  4. takım_karakteri  — takımın önceki sezon kalıntısı (gerçekleşen − beklenen puan) 2 standart hatayı aştı
  5. doğal_belirsizlik — yukarıdakiler yok ve gerçekleşen sonuca model ≥%20 olasılık vermişti
  6. açıklanamadı     — hiçbir etiket yok ve gerçekleşen sonuç modele göre düşük olasılıklıydı
Her etiketin başarısız ve başarılı tahminlerdeki sıklığı karşılaştırılır: etiket başarısızlıkta çok daha sık değilse
"açıklayıcı" sayılmaz. Etiketler nedensellik kanıtı değildir.
Ardından maç öncesi her özellik için "model bu özellikte sistematik yanılıyor mu?" sınanır (kalıntı ile ilişki,
bootstrap p, Benjamini–Hochberg q). Anlamlı çıkanlar YENİ HİPOTEZ olarak listelenir; doğrulama bağımsız veride gerekir."""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

from dynamics_study import frame
from model_diagnostics import FIRST_TEST, V1S, v5_probs
from futbol_lab.model import LogisticModel, rps
from futbol_lab.schema import outcome
from futbol_lab.versions import market_probs

HERE = os.path.dirname(os.path.abspath(__file__))


def bh(p):
    p = np.asarray(p, float); n = len(p); o = np.argsort(p)
    q = np.empty(n); q[o] = np.minimum.accumulate((p[o] * n / np.arange(1, n + 1))[::-1])[::-1]
    return np.minimum(q, 1)


def main():
    data = frame()
    data["y"] = outcome(data["home_goals"], data["away_goals"])
    data["div"] = data.index.str.split("-").str[0]
    data["kickoff"] = pd.to_datetime(data["kickoff"], utc=True)
    te = data[data["season"] >= FIRST_TEST].copy()
    p1 = pd.DataFrame(index=te.index, columns=[0, 1, 2], dtype=float)
    for s in sorted(te["season"].unique()):
        tr, ts = data[data["season"] < s], data[data["season"] == s]
        p1.loc[ts.index] = LogisticModel(V1S).fit(tr).predict_proba(ts)
    p5 = v5_probs({d: g.index.tolist() for d, g in te.groupby("div")}).set_axis([0, 1, 2], axis=1)
    keep = p5.reindex(te.index).notna().all(1)
    te = te[keep]
    P = ((p1.loc[te.index] + p5.loc[te.index]) / 2).to_numpy(float)
    y = te["y"].to_numpy()
    loss = rps(P, y)
    fail = loss >= np.quantile(loss, 0.8)
    # Etiketler
    n_prior = te.groupby(["season", "home_team"]).cumcount()  # yaklaşık: ev maçı sırası
    g_h = te.groupby(["season"]).apply(lambda d: d.reset_index().set_index("match_id")) if False else None
    cnt = {}
    prior_games = []
    for mid, r in te.sort_values("kickoff").iterrows():
        k_h, k_a = (r.season, r.home_team), (r.season, r.away_team)
        prior_games.append((mid, min(cnt.get(k_h, 0), cnt.get(k_a, 0))))
        cnt[k_h] = cnt.get(k_h, 0) + 1; cnt[k_a] = cnt.get(k_a, 0) + 1
    pg = pd.Series(dict(prior_games)).reindex(te.index)
    T = pd.DataFrame(index=te.index)
    T["veri_eksikliği"] = (pg < 5) | te["sot_share_diff"].isna()
    reds = te.get("home_red", 0).fillna(0) + te.get("away_red", 0).fillna(0)
    sot_d = te["home_sot"] - te["away_sot"]
    gd = te["home_goals"] - te["away_goals"]
    T["olağan_dışı_olay"] = (reds > 0) | ((np.sign(gd) * np.sign(sot_d) < 0) & (sot_d.abs() >= 4))
    ok = te[["odds_home", "odds_draw", "odds_away"]].notna().all(1).to_numpy()
    pm = np.full_like(P, np.nan)
    pm[ok] = market_probs(te[ok], ("odds_home", "odds_draw", "odds_away"))
    tv = 0.5 * np.abs(P - pm).sum(1)
    T["model_yanlılığı"] = (tv > 0.12) & (rps(np.nan_to_num(pm, nan=1 / 3), y) < loss - 0.05)
    # takım karakteri: önceki sezon puan kalıntısı (v1s modelinin beklenen puanına göre, geliştirme verisinde)
    exp_pts = 3 * P[:, 0] + P[:, 1]
    act_pts = np.where(y == 0, 3, np.where(y == 1, 1, 0))
    rr = pd.DataFrame({"season": te.season, "h": te.home_team, "a": te.away_team, "res": act_pts - exp_pts})
    long = pd.concat([rr[["season", "h", "res"]].rename(columns={"h": "team"}), rr[["season", "a", "res"]].assign(res=lambda d: -d.res).rename(columns={"a": "team"})])
    st = long.groupby(["season", "team"]).res.agg(["mean", "std", "count"])
    st["z"] = st["mean"] / (st["std"] / np.sqrt(st["count"]))
    seasons = sorted(te.season.unique())
    prev = {s: seasons[i - 1] for i, s in enumerate(seasons) if i}
    flag = lambda s, t: abs(st["z"].get((prev.get(s), t), 0)) > 2  # noqa: E731
    T["takım_karakteri"] = [flag(s, h) or flag(s, a) for s, h, a in zip(te.season, te.home_team, te.away_team)]
    p_real = P[np.arange(len(y)), y]
    order = ["veri_eksikliği", "olağan_dışı_olay", "model_yanlılığı", "takım_karakteri"]
    prim = np.where(T[order].any(axis=1), T[order].idxmax(axis=1), np.where(p_real >= 0.2, "doğal_belirsizlik", "açıklanamadı"))
    out = {"not": __doc__.strip(), "maç": int(len(te)), "başarısız_tahmin": int(fail.sum()), "rps_eşiği": round(float(np.quantile(loss, 0.8)), 4)}
    out["birincil_etiket_dağılımı(başarısızlar)"] = pd.Series(prim[fail]).value_counts(normalize=True).round(3).to_dict()
    out["etiket_açıklayıcılığı"] = {c: {"başarısızlarda": round(float(T[c][fail].mean()), 3), "başarılılarda": round(float(T[c][~fail].mean()), 3),
                                       "oran": round(float(T[c][fail].mean() / max(T[c][~fail].mean(), 1e-9)), 2)} for c in order}
    out["piyasa_karşılaştırması"] = {"piyasa_oranı_olan": int(ok.sum()),
                                     "başarısızlarda_piyasa_da_yanıldı(piyasa RPS ≥ eşik)": round(float((rps(pm[ok], y[ok]) >= out["rps_eşiği"])[fail[ok]].mean()), 3)}
    out["lig_bazında_başarısızlık_oranı"] = pd.Series(fail, index=te["div"]).groupby(level=0).mean().round(3).to_dict()
    # Hipotez üretimi: işaretli kalıntı (ev bakış: gerçekleşen − beklenen puan) ile maç öncesi özellikler
    feats = [c for c in te.columns if c.endswith("_diff") and c not in V1S and te[c].notna().mean() > 0.8] + ["season_frac"]
    res = act_pts - exp_pts
    rng = np.random.default_rng(1)
    hyp = []
    for f in feats:
        x = te[f].to_numpy(float)
        m = ~np.isnan(x)
        xs, rs = (x[m] - x[m].mean()) / (x[m].std() + 1e-9), res[m]
        b = float((xs * rs).mean())
        idx = rng.integers(0, m.sum(), (1000, m.sum()))
        bs = (xs[idx] * rs[idx]).mean(1)
        p = float(min(1, 2 * min((bs <= 0).mean(), (bs >= 0).mean())))
        hyp.append({"özellik": f, "kalıntı_eğimi(puan / 1 sd)": round(b, 4), "p": round(p, 4)})
    for h, q in zip(hyp, bh([h["p"] for h in hyp])):
        h["BH_q"] = round(float(q), 4)
        h["durum"] = ("YENİ HİPOTEZ: model bu özelliği eksik kullanıyor (bağımsız veride sınanmalı)" if q < 0.05 else "sistematik yanılgı yok (ayırt edilemedi)")
    out["hipotez_üretimi"] = sorted(hyp, key=lambda h: h["p"])
    out["en_büyük_hatalar"] = [{"maç": f"{r.home_team} – {r.away_team}", "lig": r.div, "sezon": r.season, "skor": f"{int(r.home_goals)}-{int(r.away_goals)}",
                                "model(ev/X/dep)": [round(float(v), 2) for v in P[i]], "etiket": prim[i]}
                               for i, r in [(i, te.iloc[i]) for i in np.argsort(-loss)[:15]]]
    json.dump(out, open(os.path.join(HERE, "results", "error_research.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: out[k] for k in ["birincil_etiket_dağılımı(başarısızlar)", "etiket_açıklayıcılığı", "piyasa_karşılaştırması"]}, ensure_ascii=False))
    print(json.dumps(out["hipotez_üretimi"][:8], ensure_ascii=False))


if __name__ == "__main__":
    main()
