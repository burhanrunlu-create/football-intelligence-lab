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
KASA, PAY = 1000.0, 20.0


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


def freeze(day, snap_p, bull_p, root=ROOT):
    s = json.loads(Path(snap_p).read_text())
    b = json.loads(Path(bull_p).read_text())
    now = dt.datetime.now(dt.timezone.utc)
    ms = [m for m in s["maçlar"] if dt.datetime.fromisoformat(m["başlama_utc"]) > now]
    k1, k2 = [], []
    for m in ms:
        base = {"match_id": m["match_id"], "lig": m["lig"], "ev": m["ev"], "deplasman": m["deplasman"],
                "başlama_utc": m["başlama_utc"]}
        ana = [o for o in m["seçenekler"] if o["ana_liste"] and o["piyasa_oranı"]]
        if ana:
            o = max(ana, key=lambda o: o["olasılık"])
            k1.append({**base, "seçenek": o["seçenek"], "olasılık": o["olasılık"], "oran": o["piyasa_oranı"],
                       "piyasa_olasılığı": o["piyasa_olasılığı"]})
        u = next((o for o in m["seçenekler"] if o["seçenek"] == "2,5 Üst" and o["piyasa_oranı"]), None)
        if u:
            k2.append({**base, "seçenek": "2,5 Üst", "olasılık": u["olasılık"], "oran": u["piyasa_oranı"],
                       "piyasa_olasılığı": u["piyasa_olasılığı"]})
    k3 = []
    for c in b["kombinasyonlar"]:
        if c.get("durum") != "üretildi": continue
        if any(dt.datetime.fromisoformat(a["başlama_utc"]) <= now for a in c["ayaklar"]): continue
        k3.append({"kategori": c["kategori"], "toplam_oran": c["toplam_oran"], "olasılık": c["birleşik_olasılık"],
                   "ayaklar": [{k: a[k] for k in ("match_id", "ev", "deplasman", "başlama_utc", "seçenek",
                                                   "olasılık", "piyasa_oranı")} for a in c["ayaklar"]]})

    def ozet(bs, p="olasılık", o="oran"):
        return {"bahis": len(bs), "yatırılan": PAY * len(bs),
                "model_beklenen_net": round(sum(PAY * (x[p] * x[o] - 1) for x in bs), 2)}
    out = {"gün": day, "sabitlendi_utc": now.isoformat(timespec="seconds"),
           "kural": f"Her kasa {KASA:.0f} sanal birim; her bahis sabit {PAY:.0f} birim. Gerçek para yok.",
           "oran_kaynağı": b["kaynak"].get("oran_zamanı"),
           "oran_notu": "Oranlar fikstür dosyasının son güncellendiği andaki piyasa ortalamasıdır; güncel değildir.",
           "kasalar": {
               "Kasa 1 – Model tekli": {"tanım": "Her maçta ana listedeki (oran ≥ 1,50) model olasılığı en yüksek seçenek.",
                                        "bahisler": k1, **ozet(k1)},
               "Kasa 2 – 2,5 Üst tekli": {"tanım": "Her maçta 2,5 Üst (H18 / kullanıcı gözlemi sınaması).",
                                          "bahisler": k2, **ozet(k2)},
               "Kasa 3 – Sistem kuponları": {"tanım": "Sistemin maç önü kaydettiği kuponlar.",
                                             "bahisler": k3, **ozet(k3, o="toplam_oran")}}}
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
    r = json.loads(Path(report_p).read_text())
    res = {}
    for e in r["maçlar"]:
        m = re.match(r"(\d+)-(\d+)", e.get("sonuç") or "")
        if m: res[(e["ev"], e["deplasman"])] = (int(m.group(1)), int(m.group(2)))
    out = {"gün": day, "değerlendirildi_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "kasalar": {}}
    for name, k in p["kasalar"].items():
        rows, net, acik = [], 0.0, 0
        for x in k["bahisler"]:
            legs = x.get("ayaklar") or [x]
            st = []
            for a in legs:
                sc = res.get((a["ev"], a["deplasman"]))
                st.append(None if sc is None else won(a["seçenek"], *sc))
            if False in st: ok = False
            elif None in st: ok = None
            else: ok = True
            o = x.get("toplam_oran") or x["oran"]
            if ok is None: acik += 1
            else: net += PAY * (o - 1) if ok else -PAY
            rows.append({"bahis": " + ".join(f'{a["ev"]}-{a["deplasman"]} {a["seçenek"]}' for a in legs),
                         "oran": o, "sonuç": {True: "tuttu", False: "tutmadı", None: "bekliyor"}[ok]})
        out["kasalar"][name] = {"satırlar": rows, "net": round(net, 2), "kasa": round(KASA + net, 2),
                                "bekleyen": acik}
    (d / "result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def ledger(root):
    """Birikimli defter: her kasa ilk gün 1000 sanal birimle başlar, sonraki günlere bakiyesiyle devam eder."""
    root = Path(root)
    names, days = {}, []
    for d in sorted(p for p in root.iterdir() if (p / "picks.json").exists()):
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
            a["bahis"] += len(k["bahisler"]); a["tuttu"] += won; a["tutmadı"] += lost
            a["bekleyen"] += r["bekleyen"]; a["yatırılan"] += PAY * (won + lost)
            row["kasalar"][n] = {"bahisler": k["bahisler"], "satırlar": r["satırlar"], "net": r["net"],
                                 "bekleyen": r["bekleyen"], "gün_sonu_bakiye": a["bakiye"],
                                 "model_beklenen_net": k.get("model_beklenen_net")}
        days.append(row)
    for a in names.values():
        n = a["tuttu"] + a["tutmadı"]
        a["isabet"] = round(a["tuttu"] / n, 3) if n else None
        a["getiri_oranı"] = round(a["net"] / a["yatırılan"], 3) if a["yatırılan"] else None
    return {"kural": f"Her kasa {KASA:.0f} sanal birimle başladı; her bahis sabit {PAY:.0f} birim. Gerçek para yok.",
            "not": "Oranlar fikstür dosyasındaki piyasa ortalamasıdır ve güncel olmayabilir. Seçimler maç önü sabitlenir, sonradan değiştirilmez.",
            "kasalar": names, "günler": days[::-1]}


def auto(log_dir, seed=ROOT):
    log = Path(log_dir)
    root = log / "virtual_bankroll"
    root.mkdir(parents=True, exist_ok=True)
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
    if not (root / today / "picks.json").exists() and snap.exists() and bull.exists():
        freeze(today, snap, bull, root)
    for d in root.iterdir():
        rep = log / "daily_tests" / d.name / "report.json"
        if (d / "picks.json").exists() and rep.exists():
            evaluate(d.name, rep, root)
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
