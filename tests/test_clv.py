import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "research"))
import clv  # noqa: E402


def _sel(tmp):
    rows = []
    for i, (h, a) in enumerate([("Atromitos", "AEK"), ("Volos", "Levadiakos")]):
        for s, o, p, m in [("MS 1", 6.6, 0.14, 0.10), ("MS 2", 1.41, 0.65, 0.70)]:
            rows.append({"kaydedildi": "2026-12-16T08:37:00+00:00", "match_id": f"G1-x-20261216-{h}-{a}", "lig": "Yunanistan",
                         "başlama": "2026-12-16 17:00", "home_team": h, "away_team": a, "seçenek": s, "olasılık": m,
                         "piyasa_oranı": o, "piyasa_olasılığı": p, "oran_zamanı": "2026-12-16T07:35:00Z", "ana_liste": s == "MS 2"})
    pd.DataFrame(rows).to_csv(os.path.join(tmp, "bulletin_selections.csv"), index=False)


def test_archive_appends_once(tmp_path):
    h = {"günler": {"2026-12-16": [{"sport": "g", "div": "G1", "tür": "açılış", "alındı": "t1", "maçlar": []}]}}
    assert clv.archive(str(tmp_path), h) == 1
    assert clv.archive(str(tmp_path), h) == 0
    assert len(json.load(open(tmp_path / "odds_history" / "2026-12-16.json"))) == 1


def test_eval_direction(tmp_path):
    _sel(str(tmp_path))
    ms = [{"ev": "Atromitos", "deplasman": "AEK", "başlama": "2026-12-16T17:00:00Z", "AvgH": 7.5, "AvgD": 4.6, "AvgA": 1.33},
          {"ev": "Volos", "deplasman": "Levadiakos", "başlama": "2026-12-16T17:00:00Z", "AvgH": 7.5, "AvgD": 4.6, "AvgA": 1.33}]
    early = [{"sport": "g", "div": "G1", "tür": "açılış", "alındı": "2026-12-16T07:35:00Z", "maçlar": ms}]
    late = [{"sport": "g", "div": "G1", "tür": "kapanış", "alındı": "2026-12-16T15:00:00Z", "maçlar": ms}]
    clv.archive(str(tmp_path), {"günler": {"2026-12-16": early + late}})
    r = clv.evaluate(str(tmp_path))
    assert r["karşılaştırılan"] == 4
    assert r["yön_uyumu"] == 1.0  # model MS 2'yi piyasadan yüksek, MS 1'i düşük gördü; piyasa o yöne kaydı
    assert r["eğim(hareket~fark)"] > 0


def test_eval_ignores_snapshot_not_after_first_odds(tmp_path):
    _sel(str(tmp_path))
    ms = [{"ev": "Atromitos", "deplasman": "AEK", "başlama": "2026-12-16T17:00:00Z", "AvgH": 7.5, "AvgD": 4.6, "AvgA": 1.33}]
    clv.archive(str(tmp_path), {"günler": {"2026-12-16": [{"sport": "g", "div": "G1", "tür": "açılış", "alındı": "2026-12-16T07:00:00Z", "maçlar": ms}]}})
    assert clv.evaluate(str(tmp_path))["karşılaştırılan"] == 0
