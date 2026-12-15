import pandas as pd
from futbol_lab.sources import football_data_org as fo

FD = [
    {"div": "E0", "ev": "Brighton Hove", "deplasman": "Nottingham", "ev_tam": "Brighton & Hove Albion FC", "deplasman_tam": "Nottingham Forest FC",
     "durum": "başlamadı", "başlama": "2026-12-19T15:00:00Z"},
    {"div": "E0", "ev": "Arsenal", "deplasman": "Chelsea", "durum": "başlamadı", "başlama": "2026-12-19T17:30:00Z"},
    {"div": "E0", "ev": "Gizemli FC", "deplasman": "Chelsea", "durum": "başlamadı", "başlama": "2026-12-20T15:00:00Z"},
    {"div": "E0", "ev": "Arsenal", "deplasman": "Brighton Hove", "durum": "bitti", "başlama": "2026-12-13T15:00:00Z", "ms": [2, 1], "iy": [1, 1]},
]
REF = ["Brighton", "Nott'm Forest", "Arsenal", "Chelsea"]
S, E = pd.Timestamp("2026-12-15", tz="UTC"), pd.Timestamp("2026-12-22", tz="UTC")


def test_fixture_rows_map_dedupe_and_unmapped():
    rows, rep = fo.fixture_rows("E0", REF, FD, S, E, existing={("Arsenal", "Chelsea")})
    assert list(zip(rows.HomeTeam, rows.AwayTeam)) == [("Brighton", "Nott'm Forest")]
    assert rows.iloc[0].Time == "15:00" and rows.iloc[0].Date == "19/12/2026"  # İngiltere saati (kışın UTC)
    assert rep["fixtures.csv_ile_aynı"] == 1 and rep["eşlenemeyen_takımlar"] == ["Gizemli FC"]


def test_recent_results_only_after_last_known():
    r = fo.recent_results("E0", REF, FD, pd.Timestamp("2026-12-12", tz="UTC"))
    assert len(r) == 1 and r.iloc[0].FTHG == 2 and r.iloc[0].FTR == "H" and r.iloc[0].HTR == "D"
    assert fo.recent_results("E0", REF, FD, pd.Timestamp("2026-12-14", tz="UTC")).empty


def test_standings_check_flags_conflict_only_with_equal_games():
    played = pd.DataFrame({"home_team": ["Arsenal", "Chelsea"], "away_team": ["Chelsea", "Brighton"], "home_goals": [2, 0], "away_goals": [0, 0]})
    st = {"tablolar": [{"sıra": [{"takım": "Arsenal", "o": 1, "p": 3}, {"takım": "Chelsea", "o": 2, "p": 0},
                                {"takım": "Brighton Hove", "takım_tam": "Brighton & Hove Albion FC", "o": 2, "p": 1}]}]}
    r = fo.standings_check("E0", played, st)
    assert r["durum"] == "çelişki var" and r["çelişkiler"][0]["takım"] == "Chelsea"
    assert r["aynı_maç_sayısında_eşleşen"] == 1 and r["maç_sayısı_farklı(biri_daha_güncel)"] == 1


def test_standings_check_verified_deduction_not_conflict():
    played = pd.DataFrame({"home_team": ["Southampton"], "away_team": ["Stoke"], "home_goals": [2], "away_goals": [0]})
    st = {"sezon": 2026, "tablolar": [{"sıra": [{"takım": "Southampton", "o": 1, "p": -1}, {"takım": "Stoke", "o": 1, "p": 0}]}]}
    r = fo.standings_check("E1", played, st)
    assert r["durum"] == "tutarlı" and r["doğrulanmış_puan_düzeltmeleri"][0]["düzeltme"] == -4
    # Kayıt olmayan sezonda aynı fark çelişki olarak kalır (varsayım yapılmaz)
    st["sezon"] = 2025
    assert fo.standings_check("E1", played, st)["durum"] == "çelişki var"
