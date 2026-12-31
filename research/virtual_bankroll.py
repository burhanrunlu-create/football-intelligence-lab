"""Sanal kasa simülasyonu (parasız). Üç strateji, her biri 1000 sanal birim, sabit 20 birim/bahis.

freeze <gün> <snapshot.json> <bulletin.json>: maç önü seçimleri sabitler (zaman damgası + SHA-256).
evaluate <gün> <report.json>: sabitlenmiş seçimleri sonuçlarla değerlendirir; seçimler değiştirilmez.
auto <log_dir>: (GitHub Actions) bugünün seçimleri yoksa sabitler, bütün günleri değerlendirir ve
    birikimli kasa defterini <log_dir>/bulletin/kasalar.json'a yazar. Kasalar günden güne devam eder.
Oranlar snapshot'taki piyasa ortalamasıdır (güncel değilse bu not olarak kaydedilir).
"""
import hashlib, json, re, sys, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "virtual_bankroll"
VOIDS = Path(__file__).resolve().parent / "virtual_bankroll_voids.json"
MANUAL = Path(__file__).resolve().parent / "manual_results.json"


def manual_results():
    """İzinli kaynak yoksa kullanılan, kaynağı işaretli kullanıcı bildirimleri: (ev, deplasman, tarih) → (skor, kaynak)."""
    if not MANUAL.exists():
        return {}
    return {(m["ev"], m["deplasman"], m["tarih"]): (tuple(m["ms"]), m["kaynak"]) for m in json.loads(MANUAL.read_text())["maçlar"]}  # geçersiz sayılan bahisler (sabitlenmiş seçimler değişmez)
KASA, PAY = 10000.0, 200.0
ALT_EN_AZ = 0.58  # 30 Ara 2026: ileriye dönük günlükte model golü düşük tahmin ediyor; altlar yalnızca belirgin güvende oynanır (strateji kuralı, model değişikliği değil)
GÜNLÜK_SINIR = {"Temkinli": 0.10, "Kalibre": 0.10, "Cesur": 1.0}
PAY_ORANI = {"Temkinli": 0.02, "Kalibre": 0.02, "Cesur": 0.10}  # güncel bakiyenin payı
HEDEF_KASA = {"Cesur": 5 * KASA}


def won(sel, hg, ag):
    t = hg + ag
    if sel == "MS 1": return hg > ag
    if sel == "MS X": return hg == ag
    if sel == "MS 2": return hg < ag
    m = re.fullmatch(r"(\d),5 (Üst|Alt)", sel)
    if m:
        line = int(m.group(1)) + 0.5
        return t > line if m.group(2) == "Üst" else t < line
    raise ValueError(sel)


TEMKİNLİ = dict(oran=(1.50, 2.10), en_fark=0.04, en_az_olasılık=0.55)
KALİBRE = dict(oran=(1.50, 3.50), fark=(0.02, 0.05), kelly=0.25, tavan=0.03, taban=50.0)
TANIM = {
    "Cesur": "Risk alan kasa; amaç bakiyeyi kısa sürede 5 katına (50.000) çıkarmak. Sistemin 15 ve üzeri kuponu (en fazla 8 maç); kupon başına güncel bakiyenin %10'u.",
    "Kalibre": "Orta halli kasa. Sistemin ~5 kuponu (bakiyenin %2'si) + modelin piyasadan 2–5 puan yüksek olasılık verdiği tekliler (oran 1,50–3,50). Daha büyük farklar "
               "geçmişte yanıltıcı çıktığı için (H20) alınmaz. Pay: çeyrek Kelly, bakiyenin en fazla %3'ü, en az 50 birim.",
    "Temkinli": "Kazanma odaklı kasa. Model ve piyasanın uyuştuğu (fark ≤ 4 puan), olasılığı ≥ %55 ve oranı 1,50–2,10 olan tekliler + sistemin ~3 kuponu. Bahis başına bakiyenin %2'si.",
}


def _balances(root):
    try:
        return {n: a["bakiye"] for n, a in ledger(root)["kasalar"].items()}
    except Exception:
        return {}


def freeze(day, snap_p, bull_p, root=ROOT):
    s = json.loads(Path(snap_p).read_text())
    b = json.loads(Path(bull_p).read_text())
    now = dt.datetime.now(dt.timezone.utc)
    B = _balances(root)
    bal = B.get("Kalibre", KASA)
    stake = {n: round(B.get(n, KASA) * PAY_ORANI[n], 1) for n in PAY_ORANI}
    HEDEF = {"3 oran civarı": "Temkinli", "5 oran civarı": "Kalibre", "15 oran ve üzeri": "Cesur"}
    ces, cps = [], {"Cesur": [], "Kalibre": [], "Temkinli": []}
    used = {"Cesur": set(), "Kalibre": set(), "Temkinli": set()}  # önceki günlerde kupona girmiş maçlar: aynı maç ikinci kez oynanmaz
    for pp in sorted(Path(root).glob("*/picks.json")):
        if pp.parent.name >= day:
            continue
        for kn, kk in json.loads(pp.read_text()).get("kasalar", {}).items():
            for x in kk.get("bahisler", []):
                used.setdefault(kn, set()).update(a["match_id"] for a in x.get("ayaklar", []))
    for c in b["kombinasyonlar"]:
        if c.get("durum") != "üretildi": continue
        if any(dt.datetime.fromisoformat(a["başlama_utc"]) <= now for a in c["ayaklar"]): continue
        kn = HEDEF.get(c["kategori"], "Cesur")
        if any(a["match_id"] in used[kn] for a in c["ayaklar"]): continue
        cps[kn].append({"kategori": c["kategori"], "toplam_oran": c["toplam_oran"], "olasılık": c["birleşik_olasılık"], "pay": stake[kn],
                    "ayaklar": [{k: a[k] for k in ("match_id", "ev", "deplasman", "başlama_utc", "seçenek",
                                                   "olasılık", "piyasa_oranı")} for a in c["ayaklar"]]})

    # Kasa içinde aynı maç hem teklide hem kuponda oynanmaz (açık ve bugünkü kupon ayakları).
    blok = {kn: used[kn] | {a["match_id"] for c in cps[kn] for a in c["ayaklar"]} for kn in used}
    ms = [m for m in s["maçlar"] if dt.datetime.fromisoformat(m["başlama_utc"]) > now]
    tem, kal = [], []
    for m in ms:
        base = {"match_id": m["match_id"], "lig": m["lig"], "ev": m["ev"], "deplasman": m["deplasman"],
                "başlama_utc": m["başlama_utc"]}
        ops = [o for o in m["seçenekler"] if o["ana_liste"] and o["piyasa_oranı"] and o["piyasa_olasılığı"] is not None
               and not (o["seçenek"].endswith("Alt") and o["olasılık"] < ALT_EN_AZ)]
        row = lambda o, pay: {**base, "seçenek": o["seçenek"], "olasılık": o["olasılık"], "oran": o["piyasa_oranı"],
                              "piyasa_olasılığı": o["piyasa_olasılığı"], "pay": pay}
        t = [o for o in ops if TEMKİNLİ["oran"][0] <= o["piyasa_oranı"] <= TEMKİNLİ["oran"][1]
             and abs(o["olasılık"] - o["piyasa_olasılığı"]) <= TEMKİNLİ["en_fark"] and o["olasılık"] >= TEMKİNLİ["en_az_olasılık"]]
        if t and m["match_id"] not in blok["Temkinli"]:
            tem.append(row(max(t, key=lambda o: o["olasılık"]), stake["Temkinli"]))
        k = [o for o in ops if KALİBRE["oran"][0] <= o["piyasa_oranı"] <= KALİBRE["oran"][1]
             and KALİBRE["fark"][0] <= o["olasılık"] - o["piyasa_olasılığı"] <= KALİBRE["fark"][1]]
        if k and m["match_id"] not in blok["Kalibre"]:
            o = max(k, key=lambda o: o["olasılık"] * o["piyasa_oranı"])
            f = max(0.0, (o["olasılık"] * o["piyasa_oranı"] - 1) / (o["piyasa_oranı"] - 1)) * KALİBRE["kelly"]
            kal.append(row(o, round(max(KALİBRE["taban"], min(f, KALİBRE["tavan"]) * bal), 1)))
    # Günlük toplam pay sınırı: en yüksek olasılıklı bahisler tutulur, gerisi o gün oynanmaz.
    def sınırla(kn, bs):
        lim = B.get(kn, KASA) * GÜNLÜK_SINIR[kn]
        keep, top = [], 0.0
        for x in sorted(bs, key=lambda x: -x["olasılık"]):
            if top + x["pay"] <= lim + 1e-6:
                keep.append(x); top += x["pay"]
        return keep
    tem_all = sınırla("Temkinli", tem + cps["Temkinli"])
    kal_all = sınırla("Kalibre", kal + cps["Kalibre"])
    def ozet(bs):
        return {"bahis": len(bs), "yatırılan": round(sum(x["pay"] for x in bs), 1),
                "model_beklenen_net": round(sum(x["pay"] * (x["olasılık"] * (x.get("toplam_oran") or x["oran"]) - 1) for x in bs), 2)}
    out = {"gün": day, "sabitlendi_utc": now.isoformat(timespec="seconds"),
           "kural": "Her kasa 10.000 sanal birimle başladı ve bakiyesiyle devam eder. Gerçek para yok.", "kasa_başlangıç": KASA,
           "oran_kaynağı": b["kaynak"].get("oran_zamanı"),
           "oran_notu": "Oranlar sabitleme anında elde olan en son piyasa ortalamasıdır (The Odds API, alınma zamanı bültende).",
           "kurallar": {"alt_en_az_olasılık": ALT_EN_AZ, "günlük_toplam_pay_sınırı": GÜNLÜK_SINIR, "tekli_kupon_çakışması": "yasak"},
           "kasalar": {n: {"tanım": TANIM[n], "bahisler": bs, **ozet(bs)}
                       for n, bs in (("Cesur", cps["Cesur"]), ("Kalibre", kal_all), ("Temkinli", tem_all))}}
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    d = Path(root) / day; d.mkdir(parents=True, exist_ok=True)
    (d / "picks.json").write_text(txt)
    (d / "picks.sha256").write_text(hashlib.sha256(txt.encode()).hexdigest() + "\n")
    return out


def evaluate(day, report_p, root=ROOT):
    d = Path(root) / day
    txt = (d / "picks.json").read_text()
    assert hashlib.sha256(txt.encode()).hexdigest() == (d / "picks.sha256").read_text().strip(), "bütünlük"
    p = json.loads(txt)
    # Kupon ayakları sonraki günlerde oynanabilir: o günün ve sonraki günlerin izinli sonuç raporlarının hepsine bakılır.
    rp = Path(report_p)
    reps = [rp] + sorted(q for q in rp.parent.parent.glob("*/report.json") if q.parent.name > day)
    res = {}
    for q in reps:
        if not q.exists(): continue
        for e in json.loads(q.read_text()).get("maçlar", []):
            m = re.match(r"(\d+)-(\d+)", e.get("sonuç") or "")
            if m: res.setdefault((e["ev"], e["deplasman"]), (int(m.group(1)), int(m.group(2))))
    out = {"gün": day, "değerlendirildi_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "kasalar": {}}
    vlist = [v for v in (json.loads(VOIDS.read_text()) if VOIDS.exists() else []) if v["gün"] == day]
    voids = {(v["kasa"], v["bahis"]): v["neden"] for v in vlist if "pay" not in v}
    fixes = {(v["kasa"], v["bahis"]): v for v in vlist if "pay" in v}  # pay düzeltmesi (hesap hatasıyla sabitlenmiş pay)
    man = manual_results()
    for name, k in p["kasalar"].items():
        rows, net, acik = [], 0.0, 0
        for x in k["bahisler"]:
            legs = x.get("ayaklar") or [x]
            st, src = [], set()
            for a in legs:
                sc = res.get((a["ev"], a["deplasman"]))
                if sc is None and (a["ev"], a["deplasman"], str(a.get("başlama_utc", ""))[:10]) in man:
                    sc, kay = man[(a["ev"], a["deplasman"], str(a.get("başlama_utc", ""))[:10])]
                    src.add(kay)
                st.append(None if sc is None else won(a["seçenek"], *sc))
            if False in st: ok = False
            elif None in st: ok = None
            else: ok = True
            o = x.get("toplam_oran") or x["oran"]
            pay = x.get("pay", PAY)
            label = " + ".join(f'{a["ev"]}-{a["deplasman"]} {a["seçenek"]}' for a in legs)
            if (name, label) in voids:
                rows.append({"bahis": label, "oran": o, "pay": pay, "sonuç": "geçersiz", "gerçek_sonuç":
                             {True: "tuttu", False: "tutmadı", None: "bekliyor"}[ok], "neden": voids[(name, label)]})
                continue
            fx = fixes.get((name, label))
            if fx:
                pay = fx["pay"]
            if ok is None: acik += 1
            else: net += pay * (o - 1) if ok else -pay
            rows.append({"bahis": label, "oran": o, "pay": pay, "sonuç": {True: "tuttu", False: "tutmadı", None: "bekliyor"}[ok],
                         **({"sonuç_kaynağı": "; ".join(sorted(src))} if src else {}),
                         **({"sabitlenen_pay": x.get("pay", PAY), "pay_düzeltme_nedeni": fx["neden"]} if fx else {})})
        out["kasalar"][name] = {"satırlar": rows, "net": round(net, 2), "kasa": round(KASA + net, 2),
                                "bekleyen": acik}
    (d / "result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def ledger(root):
    """Birikimli defter: her kasa ilk gün 1000 sanal birimle başlar, sonraki günlere bakiyesiyle devam eder."""
    root = Path(root)
    names, days = {}, []
    for d in sorted(p for p in root.iterdir() if (p / "picks.json").exists() and not p.name.startswith("_")):
        pk = json.loads((d / "picks.json").read_text())
        rs = json.loads((d / "result.json").read_text()) if (d / "result.json").exists() else {"kasalar": {}}
        row = {"gün": d.name, "sabitlendi_utc": pk["sabitlendi_utc"], "kasalar": {}}
        for n, k in pk["kasalar"].items():
            r = rs["kasalar"].get(n, {"satırlar": [], "net": 0.0, "bekleyen": len(k["bahisler"])})
            won = sum(x["sonuç"] == "tuttu" for x in r["satırlar"])
            lost = sum(x["sonuç"] == "tutmadı" for x in r["satırlar"])
            a = names.setdefault(n, {"tanım": k["tanım"], "başlangıç": KASA, "bakiye": KASA, "bahis": 0, "tuttu": 0,
                                     "tutmadı": 0, "bekleyen": 0, "yatırılan": 0.0, "net": 0.0})
            a["bakiye"] = round(a["bakiye"] + r["net"], 2)
            a["net"] = round(a["net"] + r["net"], 2)
            a["bahis"] += sum(x["sonuç"] != "geçersiz" for x in r["satırlar"]) if r["satırlar"] else len(k["bahisler"])
            a["tuttu"] += won; a["tutmadı"] += lost
            a["bekleyen"] += r["bekleyen"]
            a["yatırılan"] += sum(x.get("pay", PAY) for x in r["satırlar"] if x["sonuç"] not in ("bekliyor", "geçersiz"))
            row["kasalar"][n] = {"bahisler": k["bahisler"], "satırlar": r["satırlar"], "net": r["net"],
                                 "bekleyen": r["bekleyen"], "gün_sonu_bakiye": a["bakiye"],
                                 "model_beklenen_net": k.get("model_beklenen_net")}
        days.append(row)
    for kn, a in names.items():
        if kn in HEDEF_KASA:
            a["hedef_bakiye"] = HEDEF_KASA[kn]
            a["hedefe_ilerleme"] = round((a["bakiye"] - KASA) / (HEDEF_KASA[kn] - KASA), 3)
        n = a["tuttu"] + a["tutmadı"]
        a["isabet"] = round(a["tuttu"] / n, 3) if n else None
        a["getiri_oranı"] = round(a["net"] / a["yatırılan"], 3) if a["yatırılan"] else None
    return {"kural": f"Her kasa {KASA:.0f} sanal birimle başladı ve bakiyesiyle devam eder. Gerçek para yok.",
            "not": "Oranlar fikstür dosyasındaki piyasa ortalamasıdır ve güncel olmayabilir. Seçimler maç önü sabitlenir, sonradan değiştirilmez.",
            "kasalar": names, "günler": days[::-1]}


def auto(log_dir, seed=ROOT):
    log = Path(log_dir)
    root = log / "virtual_bankroll"
    root.mkdir(parents=True, exist_ok=True)
    # Eski adlı (Kasa 1/2/3) deneme günleri birikimli deftere girmez; _deneme altında saklanır, silinmez.
    for d in list(root.iterdir()):
        if (d / "picks.json").exists() and not set(json.loads((d / "picks.json").read_text())["kasalar"]) <= set(TANIM):
            (root / "_deneme").mkdir(exist_ok=True)
            if not (root / "_deneme" / d.name).exists():
                d.rename(root / "_deneme" / d.name)
    seed = Path(seed)
    if seed.exists():  # depoda elle sabitlenmiş günler (ör. 14 Aralık) deftere taşınır; var olan değişmez
        for d in seed.iterdir():
            if (d / "picks.json").exists() and not (root / d.name / "picks.json").exists():
                (root / d.name).mkdir(exist_ok=True)
                for f in ("picks.json", "picks.sha256"):
                    (root / d.name / f).write_bytes((d / f).read_bytes())
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    snap = log / "daily_tests" / today / "snapshot.json"
    bull = log / "bulletin" / "latest.json"
    def _eval_all():
        for d in list(root.iterdir()) + list((root / "_deneme").iterdir() if (root / "_deneme").exists() else []):
            rep = log / "daily_tests" / d.name / "report.json"
            if (d / "picks.json").exists() and rep.exists():
                evaluate(d.name, rep, root)
    _eval_all()  # önce değerlendir: yeni günün payları güncel bakiyeden hesaplanır
    if not (root / today / "picks.json").exists() and snap.exists() and bull.exists():
        freeze(today, snap, bull, root)
        _eval_all()
    out = ledger(root)
    (log / "bulletin" / "kasalar.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


if __name__ == "__main__":
    if sys.argv[1] == "auto":
        o = auto(sys.argv[2])
        print({n: (a["bakiye"], a["bekleyen"]) for n, a in o["kasalar"].items()})
    elif sys.argv[1] == "freeze":
        print(json.dumps(freeze(*sys.argv[2:5]), ensure_ascii=False, indent=1))
    else:
        print(json.dumps(evaluate(*sys.argv[2:4]), ensure_ascii=False, indent=1))
