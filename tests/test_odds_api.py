import pandas as pd

from futbol_lab.bulletin import market_odds_from_fixtures
from futbol_lab.sources import odds_api as oa

ODDS = {"ligler": {"soccer_germany_bundesliga": {"div": "D1", "alındı": "2026-12-17T08:00:00Z", "maçlar": [
    {"ev": "Bayern Munich", "deplasman": "Werder Bremen", "başlama": "2099-12-18T19:30:00Z",
     "AvgH": 1.3, "AvgD": 6.0, "AvgA": 9.0, "Avg>2.5": 1.4, "Avg<2.5": 2.9},
    {"ev": "Unknown FC", "deplasman": "Werder Bremen", "başlama": "2099-12-19T19:30:00Z", "AvgH": 2.0, "AvgD": 3.0, "AvgA": 3.0}]}}}
REF = ["Bayern Munich", "Werder Bremen", "Dortmund"]


def test_rows_map_names_and_skip_unmapped():
    df, rep = oa.rows_for_div(ODDS, "D1", REF)
    assert len(df) == 1 and df.iloc[0].HomeTeam == "Bayern Munich" and df.iloc[0]._OddsTime == "2026-12-17T08:00:00Z"
    assert rep["eşlenen"] == 1 and "Unknown FC" in rep["eşlenemeyen_takımlar"]


def test_merge_prefers_api_and_carries_time_and_source():
    fx = pd.DataFrame([{"Div": "D1", "HomeTeam": "Bayern Munich", "AwayTeam": "Werder Bremen", "AvgH": 1.5, "AvgD": 4.0, "AvgA": 6.0}])
    api, _ = oa.rows_for_div(ODDS, "D1", REF)
    m = oa.merge(fx, api)
    assert len(m) == 1 and m.iloc[0].AvgH == 1.3
    o = market_odds_from_fixtures(m, {("D1", "Bayern Munich", "Werder Bremen"): "x"}, "2026-12-11T13:07:00+00:00")
    assert o["x"]["MS 1"] == 1.3 and o["x"]["_zaman"] == "2026-12-17T08:00:00Z" and "The Odds API" in o["x"]["_kaynak"]
    assert abs(sum(o["x"]["_p"][k] for k in ("MS 1", "MS X", "MS 2")) - 1) < 1e-9


def test_add_fixtures_only_new_matches():
    sub = "Div,Date,Time,HomeTeam,AwayTeam\n"
    hist = ["Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR\nD1,01/09/2026,14:30,Bayern Munich,Werder Bremen,2,0,H\nD1,08/09/2026,14:30,Dortmund,Bayern Munich,1,1,D\n"]
    out, rep = oa.add_fixtures(sub, ODDS, "D1", hist, pd.Timestamp("2026-01-01", tz="UTC"), pd.Timestamp("2100-01-01", tz="UTC"))
    assert rep["eklenen"] == 1 and "Bayern Munich,Werder Bremen" in out
    out2, rep2 = oa.add_fixtures(out, ODDS, "D1", hist, pd.Timestamp("2026-01-01", tz="UTC"), pd.Timestamp("2100-01-01", tz="UTC"))
    assert rep2["eklenen"] == 0
