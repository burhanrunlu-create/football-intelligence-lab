from futbol_lab import postmortem as pm


def test_favorite_loses_0_4_with_shots_against_is_model_error():
    a = pm.analyse("MS 1", 0.62, 0.60, "yüksek", {"home_sot": 2, "away_sot": 8, "home_shots": 9, "away_shots": 17, "home_red": 0, "away_red": 0,
                                                 "open_odds": [1.6, 4.0, 5.5], "close_odds": [1.62, 4.0, 5.4], "goals": [0, 4]})
    assert a["ana_neden"] == "model güç/tempo hatası"


def test_red_card_and_late_market_move_found():
    a = pm.analyse("MS 1", 0.62, 0.60, "yüksek", {"home_sot": 5, "away_sot": 4, "home_red": 1, "away_red": 0,
                                                 "open_odds": [1.6, 4.0, 5.5], "close_odds": [2.1, 3.6, 3.4], "goals": [0, 1]})
    cls = {b["sınıf"] for b in a["bulgular"]}
    assert a["ana_neden"] == "kırmızı kart" and "geç bilgi / piyasa hareketi" in cls


def test_over_25_zero_goals_low_tempo_vs_finishing():
    low = pm.analyse("2,5 Üst", 0.6, 0.55, "yüksek", {"home_sot": 2, "away_sot": 1, "goals": [0, 0]}, league_avg={"sot_total": 8.5})
    high = pm.analyse("2,5 Üst", 0.6, 0.55, "yüksek", {"home_sot": 7, "away_sot": 5, "goals": [0, 0]}, league_avg={"sot_total": 8.5})
    assert low["ana_neden"] == "model güç/tempo hatası" and high["ana_neden"] == "bitiricilik / şans"


def test_no_stats_is_not_explained_away():
    a = pm.analyse("2,5 Üst", 0.55, None, "yüksek", {"goals": [0, 0]})
    assert a["ana_neden"].startswith("açıklanamadı") and not a["istatistik_var"]
