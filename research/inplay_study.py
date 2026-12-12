"""Maç içi dinamikler ve canlı model yeniden oynatma testi — StatsBomb açık verisi, 2015/16 beş lig.

Tüm sonuçlar betimleyici/keşif niteliğindedir (tek sezon). Canlı model çarpanları yalnızca
EĞİTİM yarısında (sezonun ilk yarısı, tarih sırasıyla) tahmin edilir; yeniden oynatma testi
sezonun ikinci yarısındaki maçlarda yapılır.
"""
from __future__ import annotations

import json
import os
from collections import defaultdict

import numpy as np
import pandas as pd

from statsbomb import load
from futbol_lab.evaluation import compare
from futbol_lab.inplay import LiveModel, segments
from futbol_lab.model import log_loss, rps

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = "StatsBomb açık verisi (2015/16, beş büyük lig)"


def r(x, n=3):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), n)


def main():
    D = load()
    M = D["match"].copy()
    M["date"] = pd.to_datetime(M["date"])
    M = M.sort_values(["date", "match_id"]).reset_index(drop=True)
    side = {(m.match_id, m.home): "h" for m in M.itertuples()} | {(m.match_id, m.away): "a" for m in M.itertuples()}
    goals = defaultdict(list)
    for g in D["goals"].itertuples():
        goals[g.match_id].append((g.minute, side[(g.match_id, g.team)]))
    reds = defaultdict(list)
    for c in D["cards"].itertuples():
        reds[c.match_id].append((c.minute, side[(c.match_id, c.team)]))
    shots = D["shots"]
    xg = shots.groupby(["match_id", "team"])["xg"].sum()
    out = {"kaynak": SRC, "maç": int(len(M)), "not": __doc__.strip()}

    # 1) 15 dakikalık gol zamanlaması (uzatmalar ayrı)
    g = D["goals"].copy()
    g["dilim"] = np.where((g.period == 1) & (g.minute >= 45), "45+",
                 np.where((g.period == 2) & (g.minute >= 90), "90+",
                          pd.cut(g.minute, [0, 15, 30, 45, 60, 75, 90], right=False,
                                 labels=["0-15", "15-30", "30-45", "45-60", "60-75", "75-90"]).astype(str)))
    order = ["0-15", "15-30", "30-45", "45+", "45-60", "60-75", "75-90", "90+"]
    g = g.merge(M[["match_id", "league"]], on="match_id")
    tbl = g.groupby(["league", "dilim"]).size().unstack(fill_value=0).reindex(columns=order, fill_value=0)
    share = (tbl.T / tbl.sum(axis=1)).T
    out["gol_zamanlaması"] = {"tüm": {k: r(v) for k, v in (g["dilim"].value_counts(normalize=True).reindex(order)).items()},
                              "lig": {lg: {k: r(v) for k, v in row.items()} for lg, row in share.iterrows()},
                              "ilk_yarı_payı": r((g.period == 1).mean()),
                              "gol_sayısı": int(len(g))}
    # Ligler arası dağılım farkı: ki-kare (betimleyici)
    exp = np.outer(tbl.sum(axis=1), tbl.sum(axis=0)) / tbl.values.sum()
    out["gol_zamanlaması"]["lig_farkı_ki_kare"] = {"değer": r(((tbl.values - exp) ** 2 / exp).sum(), 1),
                                                   "serbestlik": int((tbl.shape[0] - 1) * (tbl.shape[1] - 1))}

    # 2) Skor durumuna göre üretim (takım başına 90 dakikada xG ve gol), takımın sezon ortalamasına göre
    team_avg = shots.groupby("team")["xg"].sum() / M[["home", "away"]].stack().value_counts()
    acc = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])  # durum -> [dakika, xG, gol, beklenen_xG]
    red_acc = defaultdict(lambda: [0.0, 0.0, 0.0])
    sh_by = {k: v for k, v in shots.groupby("match_id")}
    for m in M.itertuples():
        segs = segments(goals[m.match_id], reds[m.match_id], max(m.end_minute, 90.0))
        s_m = sh_by.get(m.match_id)
        for s, e, gd, rd in segs:
            dur = e - s
            for team, sgn, own in [(m.home, 1, "h"), (m.away, -1, "a")]:
                st = int(np.clip(sgn * gd, -2, 2))
                if s_m is not None:
                    w = s_m[(s_m.team == team) & (s_m.minute > s) & (s_m.minute <= e)]
                    x, gl = w["xg"].sum(), w["goal"].sum()
                else:
                    x = gl = 0.0
                a = acc[st]
                a[0] += dur; a[1] += x; a[2] += gl; a[3] += team_avg.get(team, 1.3) * dur / 90
                adv = int(np.clip(-sgn * rd, -1, 1))
                b = red_acc[adv]
                b[0] += dur; b[1] += x; b[2] += team_avg.get(team, 1.3) * dur / 90
    names = {-2: "2+ geride", -1: "1 geride", 0: "eşit", 1: "1 önde", 2: "2+ önde"}
    out["skor_durumu"] = {names[k]: {"dakika_payı": r(v[0] / sum(a[0] for a in acc.values())),
                                     "xG_90": r(v[1] / v[0] * 90), "gol_90": r(v[2] / v[0] * 90),
                                     "kendi_ortalamasına_oran": r(v[1] / v[3])} for k, v in sorted(acc.items())}
    rn = {-1: "eksik (sayıca az)", 0: "eşit sayı", 1: "rakip eksik (sayıca fazla)"}
    out["kırmızı_kart"] = {rn[k]: {"dakika": int(v[0]), "xG_90": r(v[1] / v[0] * 90), "kendi_ortalamasına_oran": r(v[1] / v[2])}
                           for k, v in sorted(red_acc.items())}
    out["kırmızı_kart"]["maç_sayısı"] = int(D["cards"]["match_id"].nunique())

    # 3) Oyuncu değişikliği zamanlaması, skor durumuna göre
    sb = D["subs"].merge(M[["match_id", "home", "away"]], on="match_id")
    first_sub = []
    for (mid, team), grp in sb.groupby(["match_id", "team"]):
        t0 = grp["minute"].min()
        gd = sum((1 if s == side[(mid, team)] else -1) for mm, s in goals[mid] if mm <= t0)
        first_sub.append((int(np.clip(gd, -1, 1)), t0))
    fs = pd.DataFrame(first_sub, columns=["durum", "dakika"])
    out["ilk_değişiklik_dakikası"] = {{-1: "geride", 0: "eşit", 1: "önde"}[k]: r(v, 1) for k, v in fs.groupby("durum")["dakika"].median().items()}

    # 4) Gerçek xG ile skor: sezonun ilk yarısındaki ölçü ikinci yarıdaki averajı ne kadar öngörüyor?
    rows = []
    for m in M.itertuples():
        xh, xa = xg.get((m.match_id, m.home), 0.0), xg.get((m.match_id, m.away), 0.0)
        rows += [(m.league, m.home, m.date, m.home_score - m.away_score, xh - xa, m.home_score - xh),
                 (m.league, m.away, m.date, m.away_score - m.home_score, xa - xh, m.away_score - xa)]
    T = pd.DataFrame(rows, columns=["league", "team", "date", "gd", "xgd", "g_minus_xg"])
    T = T.sort_values("date")
    T["n"] = T.groupby("team").cumcount()
    half = T.groupby("team")["n"].transform("max") / 2
    A, B = T[T.n <= half].groupby("team").mean(numeric_only=True), T[T.n > half].groupby("team").mean(numeric_only=True)
    out["xg_skor"] = {
        "ilk_yarı_averajı→ikinci_yarı_averajı_korelasyon": r(np.corrcoef(A.gd, B.gd)[0, 1]),
        "ilk_yarı_xG_farkı→ikinci_yarı_averajı_korelasyon": r(np.corrcoef(A.xgd, B.gd)[0, 1]),
        "bitiricilik(G−xG)_kalıcılığı_korelasyon": r(np.corrcoef(A.g_minus_xg, B.g_minus_xg)[0, 1]),
        "takım": int(len(A)),
        "toplam_gol_xg_oranı": r(D["goals"].shape[0] / shots["xg"].sum()),
    }

    # 5) Rotasyon: ilk 11'de önceki lig maçına göre değişen oyuncu sayısı → takımın o maçtaki xG farkı (sezon ortalamasına göre)
    xi = D["xi"].merge(M[["match_id", "date"]], on="match_id").sort_values("date")
    rot = []
    for team, grp in xi.groupby("team"):
        prev = None
        for row in grp.itertuples():
            cur = set(json.loads(row.players))
            if prev is not None:
                rot.append((row.match_id, team, len(cur - prev)))
            prev = cur
    R = pd.DataFrame(rot, columns=["match_id", "team", "changes"])
    Tm = pd.DataFrame([(m.match_id, m.home, xg.get((m.match_id, m.home), 0) - xg.get((m.match_id, m.away), 0)) for m in M.itertuples()] +
                      [(m.match_id, m.away, xg.get((m.match_id, m.away), 0) - xg.get((m.match_id, m.home), 0)) for m in M.itertuples()],
                      columns=["match_id", "team", "xgd"])
    Tm["xgd_rel"] = Tm["xgd"] - Tm.groupby("team")["xgd"].transform("mean")
    R = R.merge(Tm, on=["match_id", "team"])
    R["grup"] = pd.cut(R["changes"], [-1, 1, 3, 11], labels=["0-1", "2-3", "4+"])
    grp = R.groupby("grup", observed=True)["xgd_rel"].agg(["mean", "count", "std"])
    out["rotasyon"] = {k: {"maç": int(v["count"]), "xG_farkı_sezon_ortalamasına_göre": r(v["mean"]),
                           "std_hata": r(v["std"] / np.sqrt(v["count"]))} for k, v in grp.iterrows()}
    out["rotasyon"]["eğim_değişiklik_başına"] = r(np.polyfit(R["changes"], R["xgd_rel"], 1)[0], 4)
    out["rotasyon"]["not"] = "Rotasyon rakip gücü ve fikstür yoğunluğuyla karışır (ör. kupa haftası); nedensel yorum yapılamaz."

    # 6) Canlı model yeniden oynatma testi
    # Maç öncesi λ: takımların O ANA KADARKİ sezon xG ortalamaları (yalnızca önceki maçlar), 5 maçlık lig ortalaması önseliyle.
    hist = defaultdict(list)  # takım -> [(xg_for, xg_against)]
    lg_hist = defaultdict(list)  # lig -> [(ev_xg, dep_xg)]
    lam = {}
    for m in M.itertuples():
        xh, xa = xg.get((m.match_id, m.home), 0.0), xg.get((m.match_id, m.away), 0.0)
        L = lg_hist[m.league]
        Lh = np.mean([a for a, _ in L]) if len(L) >= 20 else 1.5
        La = np.mean([b for _, b in L]) if len(L) >= 20 else 1.15
        avg = (Lh + La) / 2

        def rate(team, idx):
            h_ = hist[team]
            return (sum(v[idx] for v in h_) + 5 * avg) / (len(h_) + 5)
        lam[m.match_id] = (Lh * rate(m.home, 0) / avg * rate(m.away, 1) / avg, La * rate(m.away, 0) / avg * rate(m.home, 1) / avg)
        hist[m.home].append((xh, xa)); hist[m.away].append((xa, xh)); L.append((xh, xa))
    recs = [{"id": m.match_id, "lam_h": lam[m.match_id][0], "lam_a": lam[m.match_id][1], "goals": goals[m.match_id],
             "reds": reds[m.match_id], "end": max(m.end_minute, 90.0), "y": 0 if m.home_score > m.away_score else 1 if m.home_score == m.away_score else 2,
             "date": m.date} for m in M.itertuples()]
    cut = M["date"].quantile(0.5)
    train = [x for x in recs if x["date"] <= cut]
    test = [x for x in recs if x["date"] > cut]
    full = LiveModel().fit(train)
    naive = LiveModel(use_state=False, use_red=False, uniform_time=True)
    time_only = LiveModel(use_state=False, use_red=False).fit(train)
    minutes = [0, 15, 30, 45, 60, 75, 85]
    replay = {}
    y = np.array([x["y"] for x in test])
    for t in minutes:
        P = {}
        for name, mdl in [("sade", naive), ("zaman_profili", time_only), ("tam", full)]:
            ps = []
            for x in test:
                sc = (sum(1 for mm, s in x["goals"] if mm <= t and s == "h"), sum(1 for mm, s in x["goals"] if mm <= t and s == "a"))
                rd = (sum(1 for mm, s in x["reds"] if mm <= t and s == "h"), sum(1 for mm, s in x["reds"] if mm <= t and s == "a"))
                ps.append(mdl.predict(x["lam_h"], x["lam_a"], t, sc, rd))
            P[name] = np.array(ps)
        c = compare(rps(P["sade"], y), rps(P["tam"], y), 0.002, "RPS", n_boot=2000)
        conf = P["tam"].max(1)
        hit = P["tam"].argmax(1) == y
        replay[str(t)] = {"rps_sade": r(rps(P["sade"], y).mean(), 4), "rps_zaman_profili": r(rps(P["zaman_profili"], y).mean(), 4),
                          "rps_tam": r(rps(P["tam"], y).mean(), 4), "logloss_tam": r(log_loss(P["tam"], y).mean(), 4),
                          "tam_eksi_sade": {"fark": r(c.diff, 5), "aralık": [r(c.ci_low, 5), r(c.ci_high, 5)]},
                          "kalibrasyon_en_olası_sonuç": {"ortalama_güven": r(conf.mean()), "gerçekleşme": r(hit.mean())}}
    out["canlı_model"] = {"eğitim_maçı": len(train), "test_maçı": len(test), "çarpanlar": full.to_dict(),
                          "yeniden_oynatma": replay}
    json.dump(out, open(os.path.join(HERE, "results", "inplay_study.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: out[k] for k in ["gol_zamanlaması", "skor_durumu", "kırmızı_kart", "ilk_değişiklik_dakikası", "xg_skor", "rotasyon"]}, ensure_ascii=False)[:3000])
    print(json.dumps(out["canlı_model"], ensure_ascii=False))


if __name__ == "__main__":
    main()
