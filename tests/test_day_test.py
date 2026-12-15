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
    (d / "report.json").unlink(missing_ok=True)  # önceki değerlendirmeden korunan sonuçlar bu testte devre dışı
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
    monkeypatch.setattr(dt.wr, "all_results", lambda *a, **k: {})
    rep = dt.evaluate_day(str(d), feed)
    assert open(d / "snapshot.json", "rb").read() == before
    assert rep["bütünlük"].startswith("SHA-256 eşleşti")
    assert rep["sonuçlanan_maç"] == 1
    assert len(rep["çelişkili_maçlar"]) == 1
    done = [e for e in rep["maçlar"] if e["durum"] == "sonuçlandı"][0]
    assert done["sonuç"].startswith("2-1") and done["sonuç_kaynakları"][0]["kaynak"] == "test"
    assert rep["tüm_seçenekler_olasılık_puanı"]["n"] > 5 and 0 < rep["tahminler"]["n"] < rep["tüm_seçenekler_olasılık_puanı"]["n"]
    assert all(e["durum"].startswith(("sonuç bekleniyor", "sonuçlandı", "kaynaklar çelişkili")) for e in rep["maçlar"])


def test_wikipedia_results_parser():
    from futbol_lab.sources import wikipedia_results as wr
    t = """{{#invoke:Sports results|main
|update=12 December 2026
|name_ARS=[[Arsenal F.C.|Arsenal]]
|name_CHE=[[Chelsea F.C.|Chelsea]] |name_MCI=[[Manchester City F.C.|Manchester City]]
|match_ARS_CHE=[[Arsenal F.C.–Chelsea F.C. rivalry|2–1]] |match_ARS_MCI=a
|match_CHE_ARS= |match_CHE_MCI=0–0<ref>x</ref>
|match_MCI_ARS=3–3 |match_MCI_CHE=[[Manchester City F.C.–Chelsea F.C. rivalry|a]]
}}"""
    res, upd = wr.parse_results(t)
    assert upd == "12 December 2026"
    got = {(r["ev"], r["deplasman"]): r["ms"] for r in res}
    assert got == {("Arsenal", "Chelsea"): [2, 1], ("Chelsea", "Manchester City"): [0, 0], ("Manchester City", "Arsenal"): [3, 3]}


def test_team_map_one_to_one_with_abbreviations():
    m = rf.team_map(["Paris FC", "Paris SG", "Sheffield Weds", "Ath Madrid", "Ath Bilbao", "Kasimpasa"],
                    ["Paris Saint-Germain", "Paris FC", "Sheffield Wednesday", "Atlético Madrid", "Athletic Bilbao", "Kasımpaşa"])
    assert m == {"Paris Saint-Germain": "Paris SG", "Paris FC": "Paris FC", "Sheffield Wednesday": "Sheffield Weds",
                 "Atlético Madrid": "Ath Madrid", "Athletic Bilbao": "Ath Bilbao", "Kasımpaşa": "Kasimpasa"}


def test_previously_settled_results_are_kept_when_source_disappears(tmp_path, monkeypatch):
    d = tmp_path / "2026-12-12"
    shutil.copytree(SNAP, d)
    (d / "report.json").unlink(missing_ok=True)
    snap = json.load(open(d / "snapshot.json"))
    m0 = snap["maçlar"][0]
    feed = {"günler": {"2026-12-12": {"maçlar": [{"div": m0["match_id"].split("-")[0], "başlama": m0["başlama_utc"], "ev": m0["ev"], "deplasman": m0["deplasman"],
                                                  "ms": [3, 0], "iy": [1, 0], "kaynaklar": [{"kaynak": "test"}], "çelişki": False}]}}}
    monkeypatch.setattr(dt.br, "history_texts", lambda *a, **k: [])
    monkeypatch.setattr(dt.wr, "all_results", lambda *a, **k: {})
    assert dt.evaluate_day(str(d), feed)["sonuçlanan_maç"] == 1
    rep = dt.evaluate_day(str(d), {"günler": {}})  # kaynak artık sonuç vermiyor
    done = [e for e in rep["maçlar"] if e["durum"] == "sonuçlandı"]
    assert len(done) == 1 and done[0]["sonuç"] == "3-0 (İY 1-0)"
    assert done[0]["sonuç_kaynakları"][-1]["kaynak"] == "önceki değerlendirmeden korundu"
