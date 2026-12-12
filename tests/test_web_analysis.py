import json

from futbol_lab import synthetic, web_api


def test_match_analysis_and_live_calculator():
    csv = synthetic.generate().to_csv(index=False)
    up = json.loads(web_api.upcoming_matches(csv))
    o = json.loads(web_api.analyze_match(csv, up[0]["match_id"]))
    assert set(["v1", "v5", "v6", "v8"]) <= set(o["sürümler"])
    assert all(abs(sum(v[k] for k in ("ev", "beraberlik", "deplasman")) - 1) < 0.01 for v in o["sürümler"].values())
    assert o["özellikler"] and o["benzer_maçlar"]["en_yakın"] and "lambda" in o
    p = json.loads(web_api.live_probabilities(1.5, 1.1, 80, 2, 0, 0, 0))
    assert p["ev"] > 0.9


def test_match_analysis_blocked_on_critical_error():
    import pandas as pd
    df = synthetic.generate()
    df.loc[0, "away_team"] = df.loc[0, "home_team"]  # K04
    up = df[df["home_goals"].isna()].iloc[0]["match_id"]
    o = json.loads(web_api.analyze_match(df.to_csv(index=False), up))
    assert "engellendi" in o
