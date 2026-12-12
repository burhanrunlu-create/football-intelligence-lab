"""Model teşhisi (GELİŞTİRME verisi; mühürlü veri `devdata.development` ile dışlanır).

1. Kalibrasyon: güvenilirlik tabloları ve beklenen kalibrasyon hatası (ECE).
2. Belirsizlik ve modeller arası görüş ayrılığı (v1 ↔ v5): ayrılık arttıkça hata artıyor mu?
3. Otomatik hata sınıflandırma: büyük hataların türleri ve hangi maç özelliklerinde yoğunlaştığı;
   yoğunlaşmalar "aday hipotez" olarak listelenir (doğrulanmış bulgu değildir).
4. Ligler arası genellenebilirlik: bir ligde kurulan modelin diğer liglerdeki başarısı.
5. Benzer maç motoru (kNN) tahmin olarak.
6. Aday v8 = ½(v1s + v5), v1s = güç farkı + isabetli şut payı + bitiricilik şansı; v6 ile karşılaştırma.
Test sezonları ileriye doğru: her sezon için model yalnızca önceki geliştirme sezonlarıyla kurulur.
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

from dynamics_study import frame
from futbol_lab.evaluation import compare
from futbol_lab.model import LogisticModel, log_loss, rps
from futbol_lab.schema import outcome
from futbol_lab.similarity import knn_predict
from futbol_lab.versions import VERSIONS, market_probs
from data import load
from devdata import development

HERE = os.path.dirname(os.path.abspath(__file__))
FIRST_TEST = "2021/2022"
V1S = ["elo_diff", "sot_share_diff", "finish_luck_diff"]


def r(x, n=4):
    return round(float(x), n)


def brier(p, y):
    return ((p - np.eye(3)[y]) ** 2).sum(1)


def calibration(p, y, bins=10):
    out, ece = {}, 0.0
    for k, name in enumerate(["ev", "beraberlik", "deplasman"]):
        q = p[:, k]
        hit = (y == k).astype(float)
        edges = np.quantile(q, np.linspace(0, 1, bins + 1))
        idx = np.clip(np.searchsorted(edges, q, side="right") - 1, 0, bins - 1)
        rows = []
        for b in range(bins):
            m = idx == b
            if m.any():
                rows.append([r(q[m].mean(), 3), r(hit[m].mean(), 3), int(m.sum())])
                ece += m.sum() * abs(q[m].mean() - hit[m].mean())
        out[name] = rows
    return out, r(ece / (3 * len(y)), 4)


def ci(a, b, blocks):
    c = compare(a, b, 0.002, "RPS", blocks=blocks, n_boot=2000)
    return {"fark": r(c.diff, 5), "aralık": [r(c.ci_low, 5), r(c.ci_high, 5)]}


def v5_probs(test_ids_by_div):
    parts = []
    for div, ids in test_ids_by_div.items():
        df = development(load(div))
        f = VERSIONS["v5"].featurize(df, ids)
        parts.append(f.loc[ids, ["p_home", "p_draw", "p_away"]])
    return pd.concat(parts)


def main():
    data = frame()
    data["y"] = outcome(data["home_goals"], data["away_goals"])
    data["week"] = pd.to_datetime(data["kickoff"], utc=True).dt.strftime("%G-%V")
    data["div"] = data.index.str.split("-").str[0]
    data["kickoff"] = pd.to_datetime(data["kickoff"], utc=True)
    te = data[data["season"] >= FIRST_TEST]
    tests = sorted(te["season"].unique())
    P = {k: pd.DataFrame(index=te.index, columns=[0, 1, 2], dtype=float) for k in ["v1", "v1s", "knn"]}
    for s in tests:
        tr, ts = data[data["season"] < s], data[data["season"] == s]
        for name, feats in [("v1", ["elo_diff"]), ("v1s", V1S)]:
            P[name].loc[ts.index] = LogisticModel(feats).fit(tr).predict_proba(ts)
        for div, g in ts.groupby("div"):  # benzer maçlar aynı ligin geçmişinden
            P["knn"].loc[g.index] = knn_predict(data[(data["div"] == div) & (data["kickoff"] < g["kickoff"].min())], g)
    print("lojistik ve kNN tamam", flush=True)
    p5 = v5_probs({d: g.index.tolist() for d, g in te.groupby("div")})
    P["v5"] = p5.loc[te.index].set_axis([0, 1, 2], axis=1)
    keep = P["v5"].notna().all(1).to_numpy()
    te = te[keep]
    P = {k: v.loc[te.index].to_numpy(float) for k, v in P.items()}
    P["v6"] = (P["v1"] + P["v5"]) / 2
    P["v8_aday"] = (P["v1s"] + P["v5"]) / 2
    ok = te[["odds_home", "odds_draw", "odds_away"]].notna().all(1).to_numpy()
    y, wk = te["y"].to_numpy(), te["week"].to_numpy()
    out = {"yöntem": __doc__.strip(), "test_sezonları": tests, "maç": int(len(te)), "modeller": {}}
    for name, p in P.items():
        cal, ece = calibration(p, y)
        out["modeller"][name] = {"rps": r(rps(p, y).mean()), "brier": r(brier(p, y).mean()),
                                 "log_loss": r(log_loss(p, y).mean()), "isabet_1x2": r((p.argmax(1) == y).mean(), 3),
                                 "ece": ece, "kalibrasyon": cal}
    pm = market_probs(te[ok], ("odds_home", "odds_draw", "odds_away"))
    out["piyasa_referansı"] = {"maç": int(ok.sum()), "rps": r(rps(pm, y[ok]).mean()), "v6_aynı_maçlar": r(rps(P["v6"][ok], y[ok]).mean()),
                               "ece": calibration(pm, y[ok])[1], "not": "Oran kayıt zamanı bilinmiyor; yalnız referans"}
    base = rps(P["v6"], y)
    out["karşılaştırmalar"] = {f"{k}_eksi_v6": ci(base, rps(P[k], y), wk) for k in ["v1", "v5", "v1s", "knn", "v8_aday"]}
    out["karşılaştırmalar"]["v1s_eksi_v1"] = ci(rps(P["v1"], y), rps(P["v1s"], y), wk)
    out["karşılaştırmalar"]["v8_aday_eksi_v6_sezon"] = {
        s: ci(base[(te["season"] == s).to_numpy()], rps(P["v8_aday"], y)[(te["season"] == s).to_numpy()], wk[(te["season"] == s).to_numpy()])
        for s in tests}
    out["karşılaştırmalar"]["v8_aday_eksi_v6_lig"] = {
        lg: ci(base[(te["league"] == lg).to_numpy()], rps(P["v8_aday"], y)[(te["league"] == lg).to_numpy()], wk[(te["league"] == lg).to_numpy()])
        for lg in te["league"].unique()}

    # 2) Görüş ayrılığı ve belirsizlik
    dis = 0.5 * np.abs(P["v1"] - P["v5"]).sum(1)
    ent = -(P["v6"] * np.log(P["v6"])).sum(1)
    q = pd.qcut(dis, 5, labels=False)
    out["görüş_ayrılığı"] = [{"dilim": int(k), "ortalama_ayrılık": r(dis[q == k].mean(), 3), "v6_rps": r(base[q == k].mean()),
                              "v1_rps": r(rps(P["v1"], y)[q == k].mean()), "v5_rps": r(rps(P["v5"], y)[q == k].mean()),
                              "maç": int((q == k).sum())} for k in range(5)]
    qe = pd.qcut(ent, 5, labels=False)
    out["belirsizlik"] = [{"dilim": int(k), "entropi": r(ent[qe == k].mean(), 3), "v6_rps": r(base[qe == k].mean()),
                           "isabet": r((P["v6"].argmax(1) == y)[qe == k].mean(), 3)} for k in range(5)]

    # 3) Otomatik hata sınıflandırma (v6)
    p6 = P["v6"]
    fav = p6.argmax(1)
    err = pd.DataFrame({
        "favori_kaybetti": (p6.max(1) >= 0.55) & (fav != 1) & (y == 2 - fav),
        "beraberlik_kaçtı": (y == 1) & (p6[:, 1] < 0.25),
        "sürpriz_galibiyet": (p6[np.arange(len(y)), y] < 0.2),
    }, index=te.index)
    hg, ag = te["home_goals"].to_numpy(), te["away_goals"].to_numpy()
    shf, saf = te["home_sot"].to_numpy(float), te["away_sot"].to_numpy(float)
    chars = {
        "sezon_başı": te["early_season"].to_numpy() == 1,
        "sezon_sonu": te["late_season"].to_numpy() == 1,
        "yükselen_takım_var": (te["history_home"].to_numpy() < 5) | (te["history_away"].to_numpy() < 5) | (te["n_hist_home"].to_numpy() < 3) | (te["n_hist_away"].to_numpy() < 3),
        "hedefsiz_takım_var": (te["aimless_home"].to_numpy() + te["aimless_away"].to_numpy()) > 0,
        "düşme_mücadelesi": (te["relegation_fight_home"].to_numpy() + te["relegation_fight_away"].to_numpy()) > 0,
        "kısa_dinlenme": (te["rest_short_home"].to_numpy() + te["rest_short_away"].to_numpy()) > 0,
        "modeller_ayrışıyor": dis >= np.quantile(dis, 0.8),
        # Maç SONRASI açıklayıcılar (tahmin girdisi değildir; hatanın nedenini sınıflandırmak için)
        "maçta_kırmızı_kart": (te["home_red"].fillna(0).to_numpy() + te["away_red"].fillna(0).to_numpy()) > 0,
        "isabetli_şut_üstünlüğü_sonuca_ters": ((shf - saf) * (hg - ag) < 0) & (np.abs(shf - saf) >= 3),
        **{f"lig:{lg}": (te["league"] == lg).to_numpy() for lg in te["league"].unique()},
    }
    rows = []
    for e in err.columns:
        ev = err[e].to_numpy()
        base_rate = ev.mean()
        for cn, m in chars.items():
            if m.sum() < 100:
                continue
            rate = ev[m].mean()
            se = np.sqrt(base_rate * (1 - base_rate) / m.sum())
            z = (rate - base_rate) / se if se else 0
            rows.append({"hata": e, "özellik": cn, "maç": int(m.sum()), "oran": r(rate, 3), "genel_oran": r(base_rate, 3),
                         "kat": r(rate / base_rate, 2) if base_rate else None, "z": r(z, 1),
                         "maç_sonrası_bilgi": cn in ("maçta_kırmızı_kart", "isabetli_şut_üstünlüğü_sonuca_ters")})
    rows.sort(key=lambda x: -abs(x["z"]))
    out["hata_sınıflandırma"] = {"tanımlar": {"favori_kaybetti": "v6 favorisi ≥%55 ve rakip kazandı",
                                               "beraberlik_kaçtı": "beraberlik oldu, v6 beraberliğe <%25 verdi",
                                               "sürpriz_galibiyet": "gerçekleşen sonuca v6 <%20 verdi"},
                                 "oranlar": {e: r(err[e].mean(), 3) for e in err.columns}, "yoğunlaşmalar": rows[:40]}
    out["aday_hipotezler"] = [
        f"{x['özellik']} → '{x['hata']}' oranı {x['kat']} kat (z={x['z']}, {x['maç']} maç)"
        + (" [maç sonrası bilgi: tahminde kullanılamaz, açıklayıcıdır]" if x["maç_sonrası_bilgi"] else " [maç öncesi bilinir: model adayı]")
        for x in rows if abs(x["z"]) >= 3][:15]

    # 4) Ligler arası genellenebilirlik (v1s, tüm geliştirme sezonları: önceki sezonlarla kur, test sezonlarında ölç)
    gen = {}
    leagues = sorted(te["league"].unique())
    for src in leagues:
        gen[src] = {}
        for dst in leagues:
            scores = []
            for s in tests:
                tr = data[(data["season"] < s) & (data["league"] == src)]
                ts = data[(data["season"] == s) & (data["league"] == dst)]
                if len(tr) < 300 or not len(ts):
                    continue
                scores.append(rps(LogisticModel(V1S).fit(tr).predict_proba(ts), ts["y"].to_numpy()))
            gen[src][dst] = r(np.concatenate(scores).mean()) if scores else None
    out["ligler_arası"] = {"satır=eğitim ligi, sütun=test ligi (RPS, v1s)": gen}
    json.dump(out, open(os.path.join(HERE, "results", "model_diagnostics.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: out[k] for k in ["karşılaştırmalar", "piyasa_referansı", "görüş_ayrılığı", "aday_hipotezler"]}, ensure_ascii=False, indent=0)[:4000])
    print({k: (v["rps"], v["ece"]) for k, v in out["modeller"].items()})


if __name__ == "__main__":
    main()
