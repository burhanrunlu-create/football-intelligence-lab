import pandas as pd

from futbol_lab.features import EloConfig, build_features
from futbol_lab.schema import normalize
from futbol_lab.sources import football_data as fd
from futbol_lab.validation import validate

HEADER = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,AvgH,AvgD,AvgA,AvgCH,AvgCD,AvgCA\n"


def _csv(rows):
    return "﻿" + HEADER + "\n".join(rows) + "\n"


ROWS = [f"T1,0{d}/08/2022,19:00,T{d}a,T{d}b,1,0,H,2.0,3.3,3.8,2.1,3.2,3.6" for d in range(1, 10)] + [
    "T1,10/08/2022,19:00,Gaziantep,Hatayspor,3,0,H,,,,,,",  # hükmen benzeri
    "T1,11/08/2022,19:00,Erzurum BB,Hatayspor,2,2,D,2.5,3.1,2.9,2.5,3.1,2.9",
]


def test_convert_keeps_known_at_empty_and_notes_policy():
    df = fd.convert(_csv(ROWS), "2022/2023")
    assert df["odds_known_at"].isna().all()
    assert df["odds_timing_note"].dropna().str.contains("politika").all()
    assert (df["kickoff_precision"] == "saat, dilim bilinmiyor").all()
    assert "Erzurumspor" in set(df["home_team"]) and "Erzurum BB" not in set(df["home_team"])


def test_forfeit_inferred_and_excluded():
    df = fd.convert(_csv(ROWS), "2022/2023")
    f = df[df["home_team"] == "Gaziantep"].iloc[0]
    assert f["match_status"] == "hükmen" and f["match_status_basis"].startswith("çıkarım")
    rep = validate(normalize(df), as_of=pd.Timestamp("2026-01-01", tz="UTC"))
    assert any(i.code == "U06" for i in rep.warnings) and not rep.has_critical
    feats = build_features(normalize(df))
    assert not feats.loc[feats["home_team"] == "Gaziantep", "is_played"].any()
    # Hükmen maç güç hesabını etkilemez: ertesi maçta Hatayspor hâlâ başlangıç gücünde
    nxt = feats[feats["home_team"] == "Erzurumspor"].iloc[0]
    assert nxt["elo_away"] == 1500.0


def test_same_day_results_not_used_when_time_zone_unknown():
    rows = ["T1,01/08/2022,13:00,A,B,5,0,H,2,3,4,2,3,4", "T1,01/08/2022,20:00,A2,A,0,0,D,2,3,4,2,3,4",
            "T1,02/08/2022,20:00,A,C,0,0,D,2,3,4,2,3,4"]
    feats = build_features(normalize(fd.convert(_csv(rows), "2022/2023")))
    same_day = feats[feats["home_team"] == "A2"].iloc[0]
    next_day = feats[(feats["home_team"] == "A") & (feats["away_team"] == "C")].iloc[0]
    assert same_day["elo_away"] == 1500.0  # 13:00 sonucu aynı gün 20:00'de kullanılmaz
    assert next_day["elo_home"] > 1500.0
    assert set(feats["result_timing_basis"]) == {"çıkarım: ertesi gün"}


def test_promoted_team_starts_at_relegated_mean():
    s1 = ["T1,01/08/2021,19:00,Strong,Weak,4,0,H,2,3,4,2,3,4", "T1,08/08/2021,19:00,Weak,Strong,0,4,A,2,3,4,2,3,4",
          "T1,15/08/2021,19:00,Mid,Weak,3,0,H,2,3,4,2,3,4"]
    s2 = ["T1,01/08/2022,19:00,Strong,New,1,1,D,2,3,4,2,3,4", "T1,02/08/2022,19:00,Mid,Strong,1,1,D,2,3,4,2,3,4"]
    df = pd.concat([fd.convert(_csv(s1), "2021/2022"), fd.convert(_csv(s2), "2022/2023")], ignore_index=True)
    base = build_features(normalize(df))
    tuned = build_features(normalize(df), elo_cfg=EloConfig(promoted_start="düşenlerin_ortalaması"))
    row_b = base[base["away_team"] == "New"].iloc[0]
    row_t = tuned[tuned["away_team"] == "New"].iloc[0]
    assert row_b["elo_away"] == 1500.0
    # "Weak" düştü; yerine gelen takım onun sezon sonu gücüyle başlar
    last_weak = tuned[tuned["away_team"] == "Weak"].iloc[-1]  # Mid 3-0 Weak, öncesi
    mid_gain = tuned[tuned["home_team"] == "Mid"].iloc[-1]["elo_home"] - 1500.0  # Elo sıfır toplamlı
    weak_final = last_weak["elo_away"] - mid_gain
    assert abs(row_t["elo_away"] - weak_final) < 1e-6 and row_t["elo_away"] < 1500


def test_fixtures_only_for_loaded_leagues():
    results = _csv(ROWS)
    fixtures = "Div,Date,Time,HomeTeam,AwayTeam,AvgH,AvgD,AvgA\nT1,20/08/2022,19:00,T1a,T2a,2,3,4\nI2,20/08/2022,19:00,Pisa,Bari,2,3,4\n"
    df = fd.convert_auto([results, fixtures])
    assert set(df["league"]) == {"Süper Lig"}
    assert df["home_goals"].isna().sum() == 1  # yalnızca T1 fikstürü eklendi


def test_alias_applied_to_match_id():
    df = fd.convert(_csv(ROWS), "2022/2023")
    assert not df["match_id"].str.contains("Erzurum_BB").any()
