"""Çok günlük kör test özeti (parasız istatistiksel araştırma).

Sabitlenmiş günlük tahminleri (snapshot.json, SHA-256 mühürlü) DEĞİŞTİRMEDEN yeniden değerlendirir ve günleri birleştirir.
Gerçek maç önü kayıtlar ile maç başladıktan sonra maç önü verilerle üretilmiş "sonradan kör" tahminler her tabloda AYRI verilir.

Kullanım: python research/blind_test_summary.py <log_dir> <gün1> [<gün2> ...]
Çıktı: research/daily_tests/SUMMARY_<ilk>_<son>.json ve .md
"""
from __future__ import annotations

import glob
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import day_test as dt  # noqa: E402
import bulletin_run as br  # noqa: E402
from futbol_lab import results_feed as rf  # noqa: E402

HERE = os.path.dirname(__file__)


def kind(t: str) -> str:
    return "maç önü kayıt" if t.startswith("maç önü") else "sonradan kör"


def mean(xs):
    return round(float(np.mean(xs)), 4) if xs else None


def pool(reps: list) -> dict:
    sel = [dict(r, kind=kind(r["tür"]), gün=rep["gün"]) for rep in reps for r in rep["seçim_kayıtları"]]
    x12 = [dict(r, kind=kind(r["tür"])) for rep in reps for r in rep["x12_kayıtları"]]
    xm = [dict(r, kind=kind(r["tür"])) for rep in reps for r in rep["x12_piyasa_kayıtları"]]
    sk = {h: [dict(zip(("birinci", "ilk3", "p1", "p3", "tür"), r)) for rep in reps for r in rep["skor_kayıtları"][h]] for h in ("maç_sonu", "ilk_yarı")}

    def summ(rows):
        return dt.summarize([{"olasılık": r["p"], "y": r["y"]} for r in rows])

    out = {}
    for k in ("maç önü kayıt", "sonradan kör", "hepsi"):
        S = [r for r in sel if k == "hepsi" or r["kind"] == k]
        X = [r for r in x12 if k == "hepsi" or r["kind"] == k]
        M = [r for r in xm if k == "hepsi" or r["kind"] == k]
        rows = [{"olasılık": r["p"], "y": r["y"], "piyasa_oranı": r["oran"]} for r in S]
        o = {"tahminler": summ(S),
             "oranlı_ana_liste": summ([r for r in S if r["ana_liste"]]),
             "sonuç_türüne_göre": {f: summ([r for r in S if r["aile"] == f]) for f in dt.FAMILIES if any(r["aile"] == f for r in S)},
             "lige_göre": {l: summ([r for r in S if r["lig"] == l]) for l in sorted({r["lig"] for r in S})},
             "güne_göre": {g: summ([r for r in S if r["gün"] == g]) for g in sorted({r["gün"] for r in S})},
             "olasılık_aralığı": dt.bins_table(rows, "olasılık", [0, .5, .6, .7, .8, .9, 1.01], "aralık"),
             "oran_aralığı": dt.bins_table([r for r in rows if r["piyasa_oranı"]], "piyasa_oranı", [1.0, 1.3, 1.5, 1.8, 2.2, 3.0, 5.0, 100], "oran"),
             "maç_sonucu_1x2": {"n": len(X), "RPS": mean([r["RPS"] for r in X]), "log_loss": mean([r["log_loss"] for r in X]), "Brier(3 sınıf)": mean([r["Brier"] for r in X])},
             "piyasa_referansı": {"n": len(M), "model_RPS": mean([r["model_RPS"] for r in M]), "piyasa_RPS": mean([r["piyasa_RPS"] for r in M]),
                                  "model_log_loss": mean([r["model_log_loss"] for r in M]), "piyasa_log_loss": mean([r["piyasa_log_loss"] for r in M])}}
        if len(M) >= 10:
            d = np.array([r["model_RPS"] - r["piyasa_RPS"] for r in M])
            rng = np.random.default_rng(7)
            bs = [rng.choice(d, len(d)).mean() for _ in range(4000)]
            o["piyasa_referansı"]["fark_RPS(model−piyasa)"] = round(float(d.mean()), 4)
            o["piyasa_referansı"]["fark_%95_aralık"] = [round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)]
        for h in ("maç_sonu", "ilk_yarı"):
            L = [r for r in sk[h] if k == "hepsi" or kind(r["tür"]) == k]
            o[f"skor_{h}"] = {"n": len(L), "birinci_skor_isabeti": mean([float(r["birinci"]) for r in L]), "birinci_skor_ort_olasılık": mean([r["p1"] for r in L]),
                              "ilk_üç_kapsama": mean([float(r["ilk3"]) for r in L]), "ilk_üç_ort_olasılık": mean([r["p3"] for r in L])}
        out[k] = o
    # Piyasaya göre iyimserlik dilimleri (H17/H20 izleme; model değiştirilmez)
    with_q = [r for r in sel if r["q"] is not None]
    out["model_piyasa_farkına_göre"] = []
    for lo, hi, lab in [(-1, -0.02, "model piyasadan düşük"), (-0.02, 0.02, "uyumlu (±2 puan)"), (0.02, 0.07, "model +2…+7 puan"), (0.07, 1, "model +7 puandan fazla")]:
        g = [r for r in with_q if lo <= r["p"] - r["q"] < hi]
        if g:
            out["model_piyasa_farkına_göre"].append({"dilim": lab, "n": len(g), "model_ort": mean([r["p"] for r in g]), "piyasa_ort": mean([r["q"] for r in g]),
                                                    "gerçekleşme": mean([float(r["y"]) for r in g])})
    out["hata_nedenleri"] = {}
    for r in sel:
        if not r["y"]:
            out["hata_nedenleri"][r["neden"] or "belirsiz"] = out["hata_nedenleri"].get(r["neden"] or "belirsiz", 0) + 1
    return out


def kasalar(log_dir: str, days: list) -> dict:
    p = os.path.join(log_dir, "bulletin", "kasalar.json")
    if not os.path.exists(p):
        return {"durum": "kasa kaydı yok"}
    k = json.load(open(p, encoding="utf-8"))
    return {"bakiyeler": {n: {x: v.get(x) for x in ("bakiye", "tuttu", "tutmadı", "yatırılan", "net")} for n, v in k.get("kasalar", {}).items()},
            "not": "Kasalar 14 Aralık'ta başladı (12–13 Aralık için kasa kaydı yok)."}


def md(summary: dict) -> str:
    L = [f"# Kör test özeti: {summary['günler'][0]} – {summary['günler'][-1]}", "",
         f"Oluşturuldu: {summary['oluşturuldu_utc']} (UTC). Sabitlenmiş tahminler değiştirilmedi; her günün SHA-256 mührü kontrol edildi.", "",
         "Parasız istatistiksel araştırmadır. Birkaç günlük sonuçla model değiştirilmez; aynı maçın birden çok seçeneği birbirinden bağımsız değildir.", "",
         "## Günler", "", "| Gün | Maç | Sonuçlanan | Maç önü kayıt | Sonradan kör | Bütünlük |", "|---|---|---|---|---|---|"]
    for d in summary["gün_özeti"]:
        L.append(f"| {d['gün']} | {d['maç']} | {d['sonuçlanan']} | {d['maç önü kayıt']} | {d['sonradan kör']} | {d['bütünlük']} |")
    for k in ("maç önü kayıt", "sonradan kör", "hepsi"):
        o = summary["birleşik"][k]
        t = o["tahminler"]
        L += ["", f"## {k.capitalize()}", ""]
        if not t.get("n"):
            L.append("Kayıt yok."); continue
        L += [f"- Tahminler: {t['n']} (tuttu {t['başarılı']}, tutmadı {t['başarısız']}), isabet **%{100*t['isabet']:.1f}**, modelin ortalama olasılığı %{100*t['ort_olasılık']:.1f}, Brier {t['Brier']}, log-loss {t['log_loss']}"]
        a = o["oranlı_ana_liste"]
        if a.get("n"):
            L.append(f"- Oranlı ana liste: {a['n']} tercih, isabet %{100*a['isabet']:.1f} (beklenen %{100*a['ort_olasılık']:.1f})")
        x = o["maç_sonucu_1x2"]; p = o["piyasa_referansı"]
        L.append(f"- Maç sonucu (1X2) olasılıkları: {x['n']} maç, RPS {x['RPS']}, log-loss {x['log_loss']}, Brier {x['Brier(3 sınıf)']}")
        if p["n"]:
            ci = p.get("fark_%95_aralık")
            L.append(f"- Piyasa referansı ({p['n']} maç): model RPS {p['model_RPS']} / piyasa {p['piyasa_RPS']}; log-loss {p['model_log_loss']} / {p['piyasa_log_loss']}" + (f"; fark {p['fark_RPS(model−piyasa)']} (%95 aralık {ci[0]} … {ci[1]})" if ci else ""))
        for h, lab in (("maç_sonu", "Maç sonu skoru"), ("ilk_yarı", "İlk yarı skoru")):
            s = o[f"skor_{h}"]
            if s["n"]:
                L.append(f"- {lab}: {s['n']} maç, en olası skor %{100*s['birinci_skor_isabeti']:.1f} tuttu (beklenen %{100*s['birinci_skor_ort_olasılık']:.1f}); ilk üç skor kapsama %{100*s['ilk_üç_kapsama']:.1f} (beklenen %{100*s['ilk_üç_ort_olasılık']:.1f})")
        L += ["", "| Sonuç türü | n | İsabet | Ort. olasılık | Brier |", "|---|---|---|---|---|"]
        for f, s in o["sonuç_türüne_göre"].items():
            L.append(f"| {f} | {s['n']} | %{100*s['isabet']:.1f} | %{100*s['ort_olasılık']:.1f} | {s['Brier']} |")
        L += ["", "| Olasılık aralığı | n | Ort. olasılık | Gerçekleşme |", "|---|---|---|---|"]
        for b in o["olasılık_aralığı"]:
            L.append(f"| {b['aralık']} | {b['n']} | %{100*b['ort_olasılık']:.1f} | %{100*b['gerçekleşme']:.1f} |")
        if o["oran_aralığı"]:
            L += ["", "| Oran aralığı | n | Ort. olasılık | Gerçekleşme |", "|---|---|---|---|"]
            for b in o["oran_aralığı"]:
                L.append(f"| {b['oran']} | {b['n']} | %{100*b['ort_olasılık']:.1f} | %{100*b['gerçekleşme']:.1f} |")
        L += ["", "| Lig | n | İsabet | Ort. olasılık |", "|---|---|---|---|"]
        for l, s in o["lige_göre"].items():
            L.append(f"| {l} | {s['n']} | %{100*s['isabet']:.1f} | %{100*s['ort_olasılık']:.1f} |")
    L += ["", "## Model ile piyasanın ayrıştığı tahminler (bütün günler)", "", "| Dilim | n | Model | Piyasa | Gerçekleşme |", "|---|---|---|---|---|"]
    for d in summary["birleşik"]["model_piyasa_farkına_göre"]:
        L.append(f"| {d['dilim']} | {d['n']} | %{100*d['model_ort']:.1f} | %{100*d['piyasa_ort']:.1f} | %{100*d['gerçekleşme']:.1f} |")
    L += ["", "## Kayıtlı bülten tercihleri, kuponlar ve kasalar", ""]
    for d in summary["gün_özeti"]:
        b = d["maç_önü_bülten"]
        L.append(f"- {d['gün']}: maç önü kayıtlı bülten tercihleri " + (f"{b['n']} (tuttu {b['başarılı']}, isabet %{100*b['isabet']:.1f}, beklenen %{100*b['ort_olasılık']:.1f})" if b.get("n") else "yok/sonuçlanmadı")
                 + "; kuponlar: " + (", ".join(f"{c['hedef']} oran ({c['toplam_oran']}) {c['sonuç']}" for c in d["kuponlar"]) or "yok"))
    for n, v in summary["kasalar"].get("bakiyeler", {}).items():
        L.append(f"- Kasa {n}: bakiye {v.get('bakiye')}, tuttu {v.get('tuttu')}, tutmadı {v.get('tutmadı')}")
    L += ["", "## Hata nedenleri (sistemin sınıflandırması)", ""]
    for k, v in sorted(summary["birleşik"]["hata_nedenleri"].items(), key=lambda x: -x[1]):
        L.append(f"- {k}: {v}")
    L += ["", "## Test edilemeyenler", "", "- Karşılıklı gol, korner ve kart: doğrulanmış model yok; olasılık üretilmedi.",
          "- Canlı tahminler: canlı veri kaynağı yok (API-Football askıda); kayıt yok.",
          "- Şut/kart istatistiği gerektiren hata incelemeleri: football-data.co.uk sezon dosyasında istatistik bulunmayan maçlar için yapılamadı."]
    return "\n".join(L) + "\n"


def main(log_dir: str, days: list):
    feed = rf.fetch_worker(br.LIVE_URL, days=30)
    dirs = {os.path.basename(d): d for d in dt.test_dirs(log_dir)}
    reps = [dt.evaluate_day(dirs[d], feed) for d in days if d in dirs]
    summary = {"oluşturuldu_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "günler": [r["gün"] for r in reps],
               "gün_özeti": [{"gün": r["gün"], "maç": r["maç"], "sonuçlanan": r["sonuçlanan_maç"], **r["gerçek_maç_önü_vs_sonradan"], "bütünlük": r["bütünlük"],
                              "maç_önü_bülten": r["maç_önü_kayıtlı_bülten_tahminleri"],
                              "kuponlar": [{k: c[k] for k in ("hedef", "toplam_oran", "sonuç", "kaydedildi")} for c in r["kayıtlı_kuponlar"]]} for r in reps],
               "birleşik": pool(reps), "kasalar": kasalar(log_dir, days)}
    for d in summary["gün_özeti"]:
        d["maç önü kayıt"] = d.pop("maç önü kayıt"); d["sonradan kör"] = d.pop("sonradan üretilmiş kör tahmin")
    base = os.path.join(HERE, "daily_tests", f"SUMMARY_{summary['günler'][0]}_{summary['günler'][-1]}")
    json.dump(summary, open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    open(base + ".md", "w", encoding="utf-8").write(md(summary))
    return base


if __name__ == "__main__":
    print(main(sys.argv[1], sys.argv[2:]))
