import json, hashlib, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research"))
import virtual_bankroll as vb


def test_won_rules():
    assert vb.won("MS 1", 2, 1) and vb.won("MS X", 1, 1) and vb.won("MS 2", 0, 3)
    assert vb.won("2,5 Üst", 2, 1) and not vb.won("2,5 Üst", 1, 1)
    assert vb.won("3,5 Alt", 2, 1) and not vb.won("3,5 Alt", 3, 1)


def _day(root, day, picks):
    d = root / day; d.mkdir(parents=True)
    t = json.dumps(picks, ensure_ascii=False)
    (d / "picks.json").write_text(t); (d / "picks.sha256").write_text(hashlib.sha256(t.encode()).hexdigest() + "\n")


def test_evaluate_and_carry_over(tmp_path):
    single = lambda ev, sel, o: {"ev": ev, "deplasman": "B", "seçenek": sel, "oran": o, "olasılık": 0.5}
    k = lambda bs: {"Kasa 1": {"tanım": "t", "bahisler": bs}}
    _day(tmp_path, "2026-12-14", {"sabitlendi_utc": "x", "kasalar": k([single("A", "2,5 Üst", 2.0), single("C", "MS 1", 1.8)])})
    _day(tmp_path, "2026-12-15", {"sabitlendi_utc": "y", "kasalar": {"Kasa 1": {"tanım": "t", "bahisler": [
        {"kategori": "15", "toplam_oran": 15.0, "olasılık": 0.07, "ayaklar": [single("D", "MS 1", 3.0), single("E", "MS 2", 5.0)]}]}}})
    rep = tmp_path / "r.json"
    rep.write_text(json.dumps({"maçlar": [{"ev": "A", "deplasman": "B", "sonuç": "2-1 (İY 1-0)"},
                                          {"ev": "C", "deplasman": "B", "sonuç": "0-0"},
                                          {"ev": "D", "deplasman": "B", "sonuç": "1-0"}]}))
    r1 = vb.evaluate("2026-12-14", rep, tmp_path)["kasalar"]["Kasa 1"]
    assert r1["net"] == 0.0 and r1["bekleyen"] == 0
    r2 = vb.evaluate("2026-12-15", rep, tmp_path)["kasalar"]["Kasa 1"]
    assert r2["bekleyen"] == 1 and r2["net"] == 0  # E maçı sonuçlanmadı → kupon bekliyor
    led = vb.ledger(tmp_path)
    a = led["kasalar"]["Kasa 1"]
    assert a["bakiye"] == vb.KASA and a["tuttu"] == 1 and a["tutmadı"] == 1 and a["bekleyen"] == 1
    assert led["günler"][0]["gün"] == "2026-12-15"


def test_integrity_blocks_changed_picks(tmp_path):
    _day(tmp_path, "2026-12-14", {"sabitlendi_utc": "x", "kasalar": {}})
    (tmp_path / "2026-12-14" / "picks.json").write_text('{"değişti": 1}')
    rep = tmp_path / "r.json"; rep.write_text('{"maçlar": []}')
    try:
        vb.evaluate("2026-12-14", rep, tmp_path)
    except AssertionError:
        return
    raise AssertionError("bütünlük kontrolü çalışmadı")


def test_freeze_rules_alt_cap_overlap(tmp_path):
    ko = "2099-01-01T15:00:00+00:00"
    def opt(sel, p, o, q): return {"seçenek": sel, "olasılık": p, "piyasa_oranı": o, "piyasa_olasılığı": q, "ana_liste": True}
    ms = [{"match_id": f"M{i}", "lig": "L", "ev": f"E{i}", "deplasman": f"D{i}", "başlama_utc": ko,
           "seçenekler": [opt("2,5 Üst", 0.60 - i * 0.001, 1.60, 0.59)]} for i in range(8)]
    ms.append({"match_id": "ALT", "lig": "L", "ev": "X", "deplasman": "Y", "başlama_utc": ko,
               "seçenekler": [opt("2,5 Alt", 0.56, 1.70, 0.55)]})  # %58 altında alt → oynanmaz
    snap = tmp_path / "s.json"; snap.write_text(json.dumps({"maçlar": ms}))
    leg = lambda mid: {"match_id": mid, "ev": "E", "deplasman": "D", "başlama_utc": ko, "seçenek": "MS 1", "olasılık": 0.6, "piyasa_oranı": 1.6}
    bull = tmp_path / "b.json"; bull.write_text(json.dumps({"kaynak": {}, "kombinasyonlar": [
        {"durum": "üretildi", "kategori": "3 oran civarı", "toplam_oran": 2.6, "birleşik_olasılık": 0.36, "ayaklar": [leg("M0"), leg("Z")]}]}))
    out = vb.freeze("2026-12-30", snap, bull, tmp_path)["kasalar"]["Temkinli"]
    ids = [b.get("match_id") for b in out["bahisler"] if "ayaklar" not in b]
    assert "ALT" not in ids                       # alt eşiği
    assert "M0" not in ids                        # kupondaki maç teklide oynanmaz
    assert out["yatırılan"] <= vb.KASA * vb.GÜNLÜK_SINIR["Temkinli"] + 1e-6  # günlük sınır
    assert len(out["bahisler"]) == 5              # %2 pay → en fazla 5 bahis
