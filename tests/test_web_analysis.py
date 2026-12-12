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


def test_market_summary_consistent():
    from futbol_lab.web_api import market_summary
    m = market_summary(1.5, 1.1)
    assert m["tutarlılık_hatası_maks"] < 1e-5
    assert abs(sum(m["ilk_yarı_1X2"]) - 1) < 0.01
    assert m["toplam_gol_üst"]["0.5"] >= m["toplam_gol_üst"]["2.5"]


def test_live_similar_exact_state():
    import json
    import numpy as np
    from futbol_lab.web_api import live_similar
    rng = np.random.default_rng(0)
    rows = [[int(t), int(g), 0, float(x), 0.0, int(y), 0, 0] for t, g, x, y in zip(rng.integers(5, 90, 500), rng.integers(-2, 3, 500), rng.normal(0, 1, 500), rng.integers(0, 3, 500))]
    r = json.loads(live_similar(json.dumps({"satırlar": rows}), 60, 1, 0, 0, 0, 0.5, 0.2, 1.4, 1.1))
    assert r["n"] > 0 and abs(sum(r["dağılım"]) - 1) < 0.01
