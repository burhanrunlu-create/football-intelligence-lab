"""Günlük kör test: sabitlenmiş tahmin + ayrı sonuç kaynakları. Sonuçlar burada YALNIZCA test amaçlı yapay verilerdir."""
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research"))
import day_test as dt  # noqa: E402
from futbol_lab import results_feed as rf  # noqa: E402

SNAP = os.path.join(ROOT, "research", "daily_tests", "2026-12-12")


def test_name_matching_is_conservative():
    c = [{"ev": "Arsenal FC", "deplasman": "Chelsea FC"}, {"ev": "Brighton & Hove Albion FC", "deplasman": "Everton FC"}]
    assert rf.match_one("Arsenal", "Chelsea", c)["ev"] == "Arsenal FC"
    assert rf.match_one("Brighton", "Everton", c)["ev"].startswith("Brighton")
    assert rf.match_one("Liverpool", "Chelsea", c) is None
    assert rf.match_one("Man United", "Chelsea", [{"ev": "Manchester City", "deplasman": "Chelsea"}]) is None


def test_evaluate_uses_feed_flags_conflicts_and_keeps_snapshot(tmp_path, monkeypatch):
    d = tmp_path / "2026-12-12"
    shutil.copytree(SNAP, d)
    before = open(d / "snapshot.json", "rb").read()
    snap = json.load(open(d / "snapshot.json"))
    m0, m1 = snap["maçlar"][0], snap["maçlar"][1]
    div0, div1 = m0["match_id"].split("-")[0], m1["match_id"].split("-")[0]
    feed = {"günler": {"2026-12-12": {"maçlar": [
        {"div": div0, "başlama": m0["başlama_utc"], "ev": m0["ev"] + " FC", "deplasman": m0["deplasman"], "ms": [2, 1], "iy": [1, 0],
         "kaynaklar": [{"kaynak": "test", "alındı": "t"}], "çelişki": False},
        {"div": div1, "başlama": m1["başlama_utc"], "ev": m1["ev"], "deplasman": m1["deplasman"], "ms": [0, 0], "iy": [0, 0],
         "kaynaklar": [{"kaynak": "a"}, {"kaynak": "b"}], "çelişki": True}]}}}
    monkeypatch.setattr(dt.br, "history_texts", lambda *a, **k: [])
    rep = dt.evaluate_day(str(d), feed)
    assert open(d / "snapshot.json", "rb").read() == before
    assert rep["bütünlük"].startswith("SHA-256 eşleşti")
    assert rep["sonuçlanan_maç"] == 1
    assert len(rep["çelişkili_maçlar"]) == 1
    done = [e for e in rep["maçlar"] if e["durum"] == "sonuçlandı"][0]
    assert done["sonuç"].startswith("2-1") and done["sonuç_kaynakları"][0]["kaynak"] == "test"
    assert rep["tüm_seçenekler_olasılık_puanı"]["n"] > 5 and 0 < rep["tahminler"]["n"] < rep["tüm_seçenekler_olasılık_puanı"]["n"]
    assert all(e["durum"].startswith(("sonuç bekleniyor", "sonuçlandı", "kaynaklar çelişkili")) for e in rep["maçlar"])
