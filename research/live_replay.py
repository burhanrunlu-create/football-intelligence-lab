"""Canlı maç motoru — dakika dakika yeniden oynatma testi (StatsBomb olay verisi, gerçek xG).

Temel: LiveModel (maç öncesi λ + skor + kırmızı kart + kalan süre).
Genişletilmiş: kalan gol hızı, maç içi performansla güncellenir:
  z1 = takımın şu ana kadarki gerçek xG'si − maç öncesi beklentisi (maç öncesi beklenti ↔ gerçekleşen)
  z2 = son w dakikadaki xG farkı (ivme), w ∈ {5, 10, 15}
  z3 = son w dakikadaki pres payı − 0.5 (baskı)
  z4 = son w dakikadaki şut kalitesi (şut başı xG farkı)
  z5 = yapılan oyuncu değişikliği farkı
Katsayılar Poisson olabilirlik ile 2015/16'nın ilk yarısında (tarih) öğrenilir; 2015/16 ikinci yarısında ve
güncel açık veride (dönem dışı) sınanır. Bu bir YENİDEN OYNATMA testidir: gerçek zamanlı veri akışı yoktur,
dolayısıyla canlı sistem "tamamlandı" sayılmaz."""
import json
import os
from collections import defaultdict

import numpy as np

from sb_common import prep, state_at
from statsbomb import load
from futbol_lab.inplay import LiveModel, _state
from futbol_lab.model import rps
from futbol_lab.evaluation import compare

HERE = os.path.dirname(os.path.abspath(__file__))
CHECK = [15, 30, 45, 60, 70, 80, 85]
NAMES = ["xG_sapması", "son_xG_farkı", "pres_payı", "şut_kalitesi", "değişiklik_farkı"]


def arrays(D, P):
    sh = P["shots"]
    S = {k: g[["minute", "side", "xg"]].to_numpy(float, na_value=0) if False else (g.minute.to_numpy(float), (g.side == "h").to_numpy(), g.xg.fillna(0).to_numpy(float))
         for k, g in sh.groupby("match_id")}
    pr = D["press"].copy()
    home = dict(zip(P["M"].match_id, P["M"].home))
    pr["h"] = [home[m] == t for m, t in zip(pr.match_id, pr.team)]
    PR = {k: (g.minute.to_numpy(float), g.h.to_numpy(), g["count"].to_numpy(float)) for k, g in pr.groupby("match_id")}
    sb = D["subs"].copy()
    sb["h"] = [home[m] == t for m, t in zip(sb.match_id, sb.team)]
    SB = {k: (g.minute.to_numpy(float), g.h.to_numpy()) for k, g in sb.groupby("match_id")}
    return S, PR, SB


def feats(r, t, w, S, PR, SB):
    e = np.array([]), np.array([], bool), np.array([])
    m, h, x = S.get(r["id"], e)
    pm, ph, pc = PR.get(r["id"], e)
    sm, shh = SB.get(r["id"], (np.array([]), np.array([], bool)))
    pre = m < t
    rec = pre & (m >= t - w)
    xh, xa = x[pre & h].sum(), x[pre & ~h].sum()
    rh, ra = x[rec & h].sum(), x[rec & ~h].sum()
    nh, na = (rec & h).sum(), (rec & ~h).sum()
    q = (rh / nh if nh else 0.1) - (ra / na if na else 0.1)
    pw = (pm < t) & (pm >= t - w)
    ph_, pa_ = pc[pw & ph].sum(), pc[pw & ~ph].sum()
    ps = (ph_ / (ph_ + pa_) - 0.5) if ph_ + pa_ > 0 else 0.0
    sd = int(((sm < t) & shh).sum() - ((sm < t) & ~shh).sum())
    eh, ea = r["lam_h"] * t / r["end"], r["lam_a"] * t / r["end"]
    zh = np.array([xh - eh, rh - ra, ps, q, sd], float)
    za = np.array([xa - ea, ra - rh, -ps, -q, -sd], float)
    return zh, za


def rows(recs, model, w, S, PR, SB):
    out = []
    for r in recs:
        for t in CHECK:
            if t >= r["end"]:
                continue
            sc, rd = state_at(r, t)
            gd = sc[0] - sc[1]
            rem = model.remaining(t)
            adv = int(np.clip(rd[1] - rd[0], -1, 1))
            mh = model.state_mult[_state(gd)] * model.red_mult[adv]
            ma = model.state_mult[_state(-gd)] * model.red_mult[-adv]
            zh, za = feats(r, t, w, S, PR, SB)
            gh = sum(1 for m_, s in r["goals"] if m_ > t and s == "h")
            ga = sum(1 for m_, s in r["goals"] if m_ > t and s == "a")
            out.append((r, t, sc, rd, np.log(r["lam_h"] * rem * mh), np.log(r["lam_a"] * rem * ma), zh, za, gh, ga))
    return out


def fit(R, ridge=1.0):
    X = np.array([z for x in R for z in (x[6], x[7])])
    off = np.array([o for x in R for o in (x[4], x[5])])
    y = np.array([g for x in R for g in (x[8], x[9])], float)
    sd = X.std(0) + 1e-9
    Xs = X / sd
    b = np.zeros(X.shape[1])
    for _ in range(30):
        mu = np.exp(off + Xs @ b)
        g = Xs.T @ (y - mu) - ridge * b
        H = Xs.T @ (Xs * mu[:, None]) + ridge * np.eye(len(b))
        b += np.linalg.solve(H, g)
    return b / sd, sd


def evaluate(R, model, b):
    y = np.array([x[0]["y"] for x in R])
    base = np.array([model.predict(x[0]["lam_h"], x[0]["lam_a"], x[1], x[2], x[3]) for x in R])
    new = np.array([model.predict(x[0]["lam_h"] * np.exp(x[6] @ b), x[0]["lam_a"] * np.exp(x[7] @ b), x[1], x[2], x[3]) for x in R])
    return y, base, new


def summarize(R, y, base, new):
    out = {}
    ts = np.array([x[1] for x in R])
    ids = np.array([x[0]["id"] for x in R])
    for t in CHECK:
        k = ts == t
        c = compare(rps(base[k], y[k]), rps(new[k], y[k]), 0.002, n_boot=2000)
        out[str(t)] = {"n": int(k.sum()), "temel": round(float(rps(base[k], y[k]).mean()), 4), "genişletilmiş": round(float(rps(new[k], y[k]).mean()), 4),
                       "fark": round(c.diff, 5), "aralık": [round(c.ci_low, 5), round(c.ci_high, 5)]}
    c = compare(rps(base, y), rps(new, y), 0.002, n_boot=2000, blocks=ids)
    out["tümü(maç blokları)"] = {"fark": round(c.diff, 5), "aralık": [round(c.ci_low, 5), round(c.ci_high, 5)], "karar": c.verdict}
    # kalibrasyon: genişletilmiş modelde en olası sonucun olasılık dilimleri
    p = new.max(1); hit = new.argmax(1) == y
    bins = np.digitize(p, [0.5, 0.7, 0.85, 0.95])
    out["kalibrasyon(en olası sonuç)"] = {str(i): {"n": int((bins == i).sum()), "ort_olasılık": round(float(p[bins == i].mean()), 3),
                                                   "gerçekleşen": round(float(hit[bins == i].mean()), 3)} for i in range(5) if (bins == i).sum()}
    return out


def main():
    A, B = load("2015"), load("güncel")
    PA, PB = prep(A), prep(B)
    SA, SB_ = arrays(A, PA), arrays(B, PB)
    recs = [r for r in PA["recs"] if r["n_prior_h"] >= 3 and r["n_prior_a"] >= 3]
    cut = sorted(r["date"] for r in recs)[len(recs) // 2]
    tr, te = [r for r in recs if r["date"] <= cut], [r for r in recs if r["date"] > cut]
    recB = [r for r in PB["recs"] if r["n_prior_h"] >= 2 and r["n_prior_a"] >= 2]
    model = LiveModel().fit(tr)
    out = {"not": __doc__.strip(), "eğitim_maçı": len(tr), "test_2015": len(te), "test_güncel": len(recB), "pencereler": {}}
    for w in (5, 10, 15):
        Rtr = rows(tr, model, w, *SA)
        b, _ = fit(Rtr)
        res = {"katsayılar(ham birim)": dict(zip(NAMES, [round(float(v), 4) for v in b]))}
        for name, recs_, arr in (("2015_ikinci_yarı", te, SA), ("güncel(dönem_dışı)", recB, SB_)):
            R = rows(recs_, model, w, *arr)
            res[name] = summarize(R, *evaluate(R, model, b))
        out["pencereler"][f"son_{w}_dk"] = res
        print(w, json.dumps({k: v["tümü(maç blokları)"] for k, v in res.items() if k != "katsayılar(ham birim)"}, ensure_ascii=False), res["katsayılar(ham birim)"])
    # Örnek yeniden oynatma (dakika dakika) — arayüz için: test setinden 6 maç
    S, PR, SB = SA
    b10, _ = fit(rows(tr, model, 10, *SA))
    ex = []
    for r in te[:: max(1, len(te) // 6)][:6]:
        traj = []
        for t in range(0, int(r["end"]) + 1, 5):
            sc, rd = state_at(r, t)
            zh, za = feats(r, t, 10, S, PR, SB) if t > 0 else (np.zeros(5), np.zeros(5))
            p0 = model.predict(r["lam_h"], r["lam_a"], t, sc, rd)
            p1 = model.predict(r["lam_h"] * np.exp(zh @ b10), r["lam_a"] * np.exp(za @ b10), t, sc, rd)
            traj.append({"dk": t, "skor": f"{sc[0]}-{sc[1]}", "temel": [round(float(v), 3) for v in p0], "genişletilmiş": [round(float(v), 3) for v in p1]})
        ex.append({"maç": f"{r['home']} – {r['away']}", "lig": r["league"], "sonuç": ["ev", "beraberlik", "deplasman"][r["y"]], "seyir": traj})
    out["örnek_yeniden_oynatmalar"] = ex
    json.dump(out, open(os.path.join(HERE, "results", "live_replay.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
