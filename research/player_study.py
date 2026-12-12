"""Oyuncu zekâsı (StatsBomb 2015/16 beş lig + güncel set ayrı ayrı).

Soru: Takımın ortalama gücüne ek olarak, o maçta sahaya çıkan ilk 11'in kalitesi
(oyuncuların önceki maçlardaki gerçek xG/xA ve sahadayken takımın xG farkı)
maçın xG'sini ve sonucunu daha iyi açıklıyor mu?

Tüm oyuncu ölçüleri yalnızca hedef maçtan ÖNCEKİ maçlardan hesaplanır.
Katsayılar ilk yarı (tarih) maçlarda öğrenilir, ikinci yarıda sınanır.
Savunma katkısı doğrudan ölçülemiyor: "sahadayken rakip xG / 90" bir vekildir ve takım arkadaşlarıyla karışıktır.
"""
import json
import os
from collections import defaultdict

import numpy as np
import pandas as pd

from sb_common import prep, p1x2
from statsbomb import load
from futbol_lab.model import rps
from futbol_lab.evaluation import compare

HERE = os.path.dirname(os.path.abspath(__file__))
PRIOR_MIN = 450.0  # büzülme: 5 maçlık önsel


def stints(D, P):
    """(match, team, player) → (başlangıç, bitiş) dakika."""
    M = P["M"].set_index("match_id")
    out = {}
    for x in D["players"].itertuples():
        out[(x.match_id, x.team, x.player)] = [0.0, float(M.at[x.match_id, "end_minute"])]
    for s in D["subs"].itertuples():
        k = (s.match_id, s.team, s.player_off)
        if k in out:
            out[k][1] = min(out[k][1], float(s.minute))
        out[(s.match_id, s.team, s.player_on)] = [float(s.minute), float(M.at[s.match_id, "end_minute"])]
    for c in D["cards"].itertuples():
        if c.card in ("Red Card", "Second Yellow"):
            k = (c.match_id, c.team, c.player)
            if k in out:
                out[k][1] = min(out[k][1], float(c.minute))
    return out


def run(set_name):
    D = load(set_name)
    P = prep(D)
    M = P["M"]
    sh = P["shots"]
    xg_by_shot = dict(zip(sh.shot_id, sh.xg))
    pxg = sh.groupby(["match_id", "player"])["xg"].sum()
    kp = D["keypass"].copy()
    kp["xa"] = kp["shot_id"].map(xg_by_shot).fillna(0)
    pxa = kp.groupby(["match_id", "player"])["xa"].sum()
    st = stints(D, P)
    shots_by = {k: g for k, g in sh.groupby("match_id")}
    xi = {(r.match_id, r.team): set(D["players"].loc[(D["players"].match_id == r.match_id) & (D["players"].team == r.team), "player"])
          for r in D["xi"].itertuples()}
    starters = D["players"].groupby(["match_id", "team"])["player"].apply(set).to_dict()
    # Oyuncu birikimleri (yalnızca geçmiş)
    acc = defaultdict(lambda: np.zeros(4))  # dakika, xg+xa, takım xg sahadayken, rakip xg sahadayken
    lg_rate = defaultdict(lambda: [0.0, 0.0])
    team_last_xi, team_hist_idx = {}, defaultdict(list)
    rows = []
    rec_by = {r["id"]: r for r in P["recs"]}
    for m in M.itertuples():
        r = rec_by[m.match_id]
        feats = {}
        for team, opp in ((m.home, m.away), (m.away, m.home)):
            S = starters.get((m.match_id, team), set())
            att, dfn, known = [], [], 0
            for p in S:
                a = acc[p]
                base_a = 0.25
                att.append((a[1] + base_a * PRIOR_MIN / 90) / (a[0] + PRIOR_MIN) * 90)
                dfn.append(((a[2] - a[3]) + 0.0) / (a[0] + PRIOR_MIN) * 90)
                known += a[0] >= 270
            ix_att, ix_dfn = float(np.sum(att)), float(np.mean(dfn)) if dfn else 0.0
            hist = team_hist_idx[team]
            dev_att = ix_att - np.mean([h[0] for h in hist]) if len(hist) >= 3 else 0.0
            dev_dfn = ix_dfn - np.mean([h[1] for h in hist]) if len(hist) >= 3 else 0.0
            prev = team_last_xi.get(team)
            cont = len(S & prev) / 11 if prev else np.nan
            # en çok oynayan 3 oyuncudan kaçı yok
            core = sorted({p for (mid, t, p) in [] }) if False else None
            feats[team] = dict(dev_att=dev_att, dev_dfn=dev_dfn, cont=cont, known=known, n_hist=len(hist))
            team_hist_idx[team].append((ix_att, ix_dfn))
            team_last_xi[team] = S
        sg = shots_by.get(m.match_id)
        xh = float(sg.loc[sg.team == m.home, "xg"].sum()) if sg is not None else 0.0
        xa = float(sg.loc[sg.team == m.away, "xg"].sum()) if sg is not None else 0.0
        fh, fa = feats[m.home], feats[m.away]
        rows.append(dict(match_id=m.match_id, league=m.league, date=m.date, lam_h=r["lam_h"], lam_a=r["lam_a"], xh=xh, xa=xa, y=r["y"],
                         att_h=fh["dev_att"], att_a=fa["dev_att"], dfn_h=fh["dev_dfn"], dfn_a=fa["dev_dfn"],
                         cont_h=fh["cont"], cont_a=fa["cont"], ok=min(fh["n_hist"], fa["n_hist"]) >= 3))
        # Maç sonrası birikimleri güncelle
        for (mid, team, p), (t0, t1) in [(k, v) for k, v in st.items() if k[0] == m.match_id]:
            mins = max(t1 - t0, 0.0)
            a = acc[p]
            a[0] += mins
            a[1] += pxg.get((mid, p), 0.0) + pxa.get((mid, p), 0.0)
            if sg is not None:
                on = sg[(sg.minute >= t0) & (sg.minute < t1)]
                a[2] += on.loc[on.team == team, "xg"].sum()
                a[3] += on.loc[on.team != team, "xg"].sum()
    R = pd.DataFrame(rows)
    R = R[R.ok].reset_index(drop=True)
    cut = R["date"].quantile(0.5)
    tr, te = R[R.date <= cut], R[R.date > cut]

    def design(d):
        # ev xG: log(xh/lam_h) ~ b1*att_h + b2*dfn_a(rakip savunma, işareti ters) ; deplasman simetrik
        Xh = np.c_[d.att_h, -d.dfn_a]
        Xa = np.c_[d.att_a, -d.dfn_h]
        yh = np.log((d.xh + 0.1) / (d.lam_h + 0.1))
        ya = np.log((d.xa + 0.1) / (d.lam_a + 0.1))
        return np.r_[Xh, Xa], np.r_[yh, ya]
    X, y = design(tr)
    X1 = np.c_[np.ones(len(X)), X]
    b = np.linalg.lstsq(X1, y, rcond=None)[0]
    Xt, yt = design(te)
    res_base = yt - b[0]
    res_new = yt - np.c_[np.ones(len(Xt)), Xt] @ b
    xg_cmp = compare(res_base ** 2, res_new ** 2, 0.0, n_boot=2000)
    # 1X2 etkisi
    lh_new = te.lam_h * np.exp(b[1] * te.att_h - b[2] * te.dfn_a)
    la_new = te.lam_a * np.exp(b[1] * te.att_a - b[2] * te.dfn_h)
    pb = np.array([p1x2(a, c) for a, c in zip(te.lam_h, te.lam_a)])
    pn = np.array([p1x2(a, c) for a, c in zip(lh_new, la_new)])
    yy = te.y.to_numpy()
    r_cmp = compare(rps(pb, yy), rps(pn, yy), 0.002, n_boot=2000)
    # Kadro sürekliliği: düşük süreklilik (rotasyon) maç xG'sini düşürüyor mu? (ilk 11 kalitesi kontrolsüz, tanımlayıcı)
    C = pd.concat([pd.DataFrame({"cont": R.cont_h, "r": np.log((R.xh + .1) / (R.lam_h + .1))}),
                   pd.DataFrame({"cont": R.cont_a, "r": np.log((R.xa + .1) / (R.lam_a + .1))})]).dropna()
    slope = np.polyfit(C.cont, C.r, 1)[0]
    bs = [np.polyfit(*C.sample(frac=1, replace=True, random_state=i)[["cont", "r"]].to_numpy().T, 1)[0] for i in range(300)]
    return {"set": set_name, "maç(≥3 geçmiş maç)": int(len(R)), "eğitim": int(len(tr)), "test": int(len(te)),
            "katsayılar": {"sabit": round(b[0], 4), "ilk11_hücum_sapması": round(b[1], 4), "rakip_ilk11_savunma_sapması": round(b[2], 4)},
            "xG_tahmin_hatası(kare log)": {"fark(yeni-eski)": round(xg_cmp.diff, 5), "aralık": [round(xg_cmp.ci_low, 5), round(xg_cmp.ci_high, 5)]},
            "1X2_RPS": {"fark": round(r_cmp.diff, 5), "aralık": [round(r_cmp.ci_low, 5), round(r_cmp.ci_high, 5)], "karar": r_cmp.verdict},
            "kadro_sürekliliği_eğimi(log xG / tam değişim)": {"eğim": round(slope, 4), "aralık": [round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)]},
            "sapma_dağılımı": {"hücum_sd": round(float(R.att_h.std()), 4), "savunma_sd": round(float(R.dfn_h.std()), 4)}}


def main():
    out = {"not": __doc__.strip(), "sonuçlar": [run("2015"), run("güncel")]}
    json.dump(out, open(os.path.join(HERE, "results", "player_study.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    for r in out["sonuçlar"]:
        print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
