import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research"))
import extra_picks as ep


def test_won_and_combo_consistency():
    assert ep.won("MS 1 & 2,5 Üst", 3, 1) and not ep.won("MS 1 & 2,5 Üst", 1, 0) and ep.won("Dep 1,5 Üst", 0, 2)
    m = {"λ": [1.6, 1.0]}
    c = ep.combos(m, {"MS 1": 0.5, "MS 2": 0.25, "2,5 Üst": 0.55})
    assert 0 < c["MS 1 & 2,5 Üst"] < 0.5 and 0 < c["MS 2 & 2,5 Üst"] < 0.25


def test_freeze_is_immutable_and_evaluates(tmp_path):
    ko = "2999-01-01T18:00:00+00:00"
    import datetime as dt
    ko = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5)).isoformat()
    b = {"üretildi": "x", "maçlar": [{"match_id": "A", "lig": "L", "ev": "E", "deplasman": "D", "başlama_utc": ko,
                                      "veri_yeterliliği": "yüksek", "λ": [1.5, 1.2]}],
         "seçenekler": [{"match_id": "A", "seçenek": s, "olasılık": p} for s, p in
                        (("Ev 1,5 Üst", 0.44), ("3,5 Üst", 0.30), ("MS 1", 0.45), ("MS 2", 0.28), ("2,5 Üst", 0.55), ("İY 1,5 Üst", 0.69))]}
    bp = tmp_path / "b.json"; bp.write_text(json.dumps(b))
    root = tmp_path / "ep"
    o = ep.freeze("2026-12-30", bp, root)
    assert len(o["tercihler"]) == 1 and o["tercihler"][0]["seçenek"] != "İY 1,5 Üst"
    b["seçenekler"][0]["olasılık"] = 0.69; bp.write_text(json.dumps(b))
    assert ep.freeze("2026-12-30", bp, root) == o  # ikinci çağrı değiştirmez
    tests = tmp_path / "t" / "2026-12-30"; tests.mkdir(parents=True)
    (tests / "report.json").write_text(json.dumps({"maçlar": [{"ev": "E", "deplasman": "D", "başlama_utc": ko, "sonuç": "3-1 (İY 1-0)"}]}))
    s = ep.evaluate(root, tmp_path / "t")
    assert s["tercihler"][0]["durum"] in ("tuttu", "tutmadı") and sum(v["n"] for v in s["türe_göre"].values()) == 1
