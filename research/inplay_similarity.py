"""Maç içi benzer durum motoru: tahmin değeri (LiveModel ile karşılaştırma) ve arayüz bankası.
Banka 2015/16'nın ilk yarısıyla kurulur; 2015/16 ikinci yarısında ve güncel sette sınanır.
Arayüz bankası tüm StatsBomb verisinden oluşur (yalnızca açıklama amaçlı, tahmin değeri bu dosyadaki testte ölçülür)."""
import json
import os

import numpy as np

from sb_common import prep, state_at
from statsbomb import load
from futbol_lab.inplay import LiveModel
from futbol_lab.similarity import similar_states
from futbol_lab.model import rps
from futbol_lab.evaluation import compare

HERE = os.path.dirname(os.path.abspath(__file__))
CHECK = [15, 30, 45, 60, 75, 85]


def bank_rows(P, recs):
    sh = P["shots"]
    S = {k: (g.minute.to_numpy(float), (g.side == "h").to_numpy(), g.xg.fillna(0).to_numpy(float)) for k, g in sh.groupby("match_id")}
    out = []
    for r in recs:
        m, h, x = S.get(r["id"], (np.array([]), np.array([], bool), np.array([])))
        for t in range(5, 90, 5):
            sc, rd = state_at(r, t)
            pre = m < t
            out.append([t, int(np.clip(sc[0] - sc[1], -3, 3)), int(np.clip(rd[0] - rd[1], -1, 1)),
                        float(x[pre & h].sum() - x[pre & ~h].sum()), float(np.log(r["lam_h"] / r["lam_a"])), r["y"],
                        sum(1 for mm, s in r["goals"] if mm > t and s == "h"), sum(1 for mm, s in r["goals"] if mm > t and s == "a"),
                        r["id"], sc, rd, r])
    return out


def main():
    A, B = load("2015"), load("güncel")
    PA, PB = prep(A), prep(B)
    recs = [r for r in PA["recs"] if r["n_prior_h"] >= 3 and r["n_prior_a"] >= 3]
    cut = sorted(r["date"] for r in recs)[len(recs) // 2]
    tr, te = [r for r in recs if r["date"] <= cut], [r for r in recs if r["date"] > cut]
    bank = np.array([b[:8] for b in bank_rows(PA, tr)], float)
    live = LiveModel().fit(tr)
    out = {"not": __doc__.strip(), "banka_durumu": int(len(bank))}
    for name, P, rr in (("2015_ikinci_yarı", PA, te), ("güncel(dönem_dışı)", PB, [r for r in PB["recs"] if r["n_prior_h"] >= 2 and r["n_prior_a"] >= 2])):
        rows = [b for b in bank_rows(P, rr) if b[0] in CHECK]
        y = np.array([b[5] for b in rows])
        pl = np.array([live.predict(b[11]["lam_h"], b[11]["lam_a"], b[0], b[9], b[10]) for b in rows])
        ns = []
        pk = []
        for b in rows:
            s = similar_states(bank, b[:5], k=200)
            ns.append(s["n"])
            pk.append(np.array(s["dağılım"]) if s["dağılım"] else pl[len(pk)])
        pk = np.array(pk)
        # karışım: canlı model + benzer durumlar (önsel ağırlık 100 durum)
        w = np.array(ns)[:, None] / (np.array(ns)[:, None] + 100)
        pm = (1 - w) * pl + w * pk
        ids = np.array([b[8] for b in rows])
        res = {}
        for lab, p in (("benzer_durumlar", pk), ("karışım", pm)):
            c = compare(rps(pl, y), rps(p, y), 0.002, n_boot=2000, blocks=ids)
            res[lab + "_eksi_canlı_model"] = {"fark": round(c.diff, 5), "aralık": [round(c.ci_low, 5), round(c.ci_high, 5)], "karar": c.verdict}
        res["dakikaya_göre(benzer−canlı)"] = {str(t): round(float((rps(pk, y) - rps(pl, y))[np.array([b[0] for b in rows]) == t].mean()), 5) for t in CHECK}
        res["ort_örneklem"] = round(float(np.mean(ns)), 1)
        out[name] = res
        print(name, json.dumps(res, ensure_ascii=False))
    # Arayüz bankası: tüm maçlar (2015 + güncel), kompakt
    full = [b[:8] for b in bank_rows(PA, PA["recs"])] + [b[:8] for b in bank_rows(PB, PB["recs"])]
    json.dump({"alanlar": ["dakika", "gol_farkı", "eksik_farkı", "xg_farkı", "güç_farkı", "sonuç", "kalan_ev", "kalan_dep"],
               "kaynak": "StatsBomb açık verisi (2015/16 beş lig + 2018 sonrası açık turnuva/lig maçları)",
               "satırlar": [[int(r[0]), int(r[1]), int(r[2]), round(r[3], 2), round(r[4], 2), int(r[5]), int(r[6]), int(r[7])] for r in full]},
              open(os.path.join(HERE, "results", "inplay_bank.json"), "w"), separators=(",", ":"))
    json.dump(out, open(os.path.join(HERE, "results", "inplay_similarity.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
