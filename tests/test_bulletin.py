import numpy as np

from futbol_lab.bulletin import build_selections, coupons, settle


def _m(mid, p_home=0.6, suff="yüksek"):
    stats = {"elo_ev": 1600, "elo_dep": 1500, "λ_ev": 1.6, "λ_dep": 1.0, "son5_puan_ev": 10, "son5_puan_dep": 5, "son10_attığı_ev": 1.8,
             "son10_yediği_ev": 0.9, "son10_attığı_dep": 1.1, "son10_yediği_dep": 1.4, "son10_2.5üst_ev": 0.6, "son10_2.5üst_dep": 0.5,
             "son10_kg_ev": 0.5, "son10_kg_dep": 0.5, "iç_saha_son5_puan_ev": 12, "dış_saha_son5_puan_dep": 4, "isabetli_şut_payı_ev": 0.55,
             "isabetli_şut_payı_dep": 0.45, "lig_maç_başı_gol(bu sezon)": 2.7, "ilk_yarı_gol_payı(lig)": 0.44, "korner_beklentisi": 10.0,
             "kart_beklentisi": 4.0, "v1": [0.6, 0.25, 0.15], "v5": [0.58, 0.25, 0.17], "v1_v5_ayrılığı": 0.02}
    return {"match_id": mid, "lig": "Test", "lig_sürümü": "v1", "lig_sürüm_durumu": "sınanmadı", "başlama": "2030-01-01 15:00", "ev": "A" + mid, "deplasman": "B" + mid,
            "veri_yeterliliği": suff, "sezon_maçı(ev,dep)": [10, 10], "olasılıklar": {"MS 1": p_home, "MS X": 0.25, "MS 2": 0.75 - p_home, "KG Var": 0.5},
            "duyarlılık": {"KG Var": 0.01}, "ayrılık": 0.02, "istatistikler": stats}


VAL = {"türler": {"MS 1": {"durum": "doğrulandı"}, "MS X": {"durum": "doğrulandı"}, "MS 2": {"durum": "doğrulandı"}, "KG Var": {"durum": "doğrulanmadı"}}}


def test_unvalidated_types_are_hidden():
    sels, hidden = build_selections([_m("X1")], VAL, {}, "2030-01-01T00:00:00+00:00")
    assert "KG Var" in hidden["doğrulanmayan_türler"] and all(s["seçenek"] != "KG Var" for s in sels)
    assert sels == sorted(sels, key=lambda s: -s["olasılık"])
    assert all(s["gerekçeler"] for s in sels)


def test_coupon_requires_real_odds_and_meets_minimum():
    ms = [_m(f"M{i}", 0.55 + 0.02 * i) for i in range(8)]
    odds = {m["match_id"]: {"MS 1": round(1 / m["olasılıklar"]["MS 1"] * 0.95, 2), "_p": {"MS 1": m["olasılıklar"]["MS 1"]}, "_kaynak": "test"} for m in ms}
    sels, _ = build_selections(ms, VAL, odds, "t")
    cats = ({"ad": "3", "hedef": 3.0, "aralık": (2.6, 3.8)}, {"ad": "imkansız", "hedef": 1000.0, "aralık": (900.0, 2000.0)})
    cs = coupons(sels, categories=cats, max_per_league=10)
    ok = cs[0]
    assert ok["durum"] == "üretildi" and 2.6 <= ok["toplam_oran"] <= 3.8
    assert len({l["match_id"] for l in ok["ayaklar"]}) == len(ok["ayaklar"])
    assert abs(ok["birleşik_olasılık"] - np.prod([l["olasılık"] for l in ok["ayaklar"]])) < 1e-3
    assert cs[1]["durum"] == "üretilemedi"  # hedef için oran uydurulmaz
    assert all(s["piyasa_oranı"] is None for s in sels if s["seçenek"] != "MS 1")
    # ana liste yalnızca gerçek oranı olan seçenekler
    assert all(s["ana_liste"] == (s["piyasa_oranı"] is not None and s["piyasa_oranı"] >= 1.50) for s in sels)


def test_coupons_disjoint_minimal_and_no_tiny_odds():
    ms = [_m(f"M{i}", 0.45 + 0.03 * (i % 8)) for i in range(16)]
    odds = {m["match_id"]: {"MS 1": round(1 / m["olasılıklar"]["MS 1"] * 0.95, 2), "_p": {"MS 1": m["olasılıklar"]["MS 1"]}, "_kaynak": "test"} for m in ms}
    odds["M0"]["MS 1"] = 1.05  # çok düşük oran: kullanılmamalı
    sels, _ = build_selections(ms, VAL, odds, "t")
    cs = coupons(sels, max_per_league=10)
    made = [c for c in cs if c["durum"] == "üretildi"]
    assert made
    ids = [l["match_id"] for c in made for l in c["ayaklar"]]
    assert len(ids) == len(set(ids)), "aynı maç iki kuponda"
    assert all(l["piyasa_oranı"] >= 1.50 for c in made for l in c["ayaklar"])
    for c in made:  # en az ayak: bir ayak çıkarılınca alt sınırın altına düşmeli
        lo = {"3 oran civarı": 2.6, "5 oran civarı": 4.2, "15 oran ve üzeri": 12.5}[c["kategori"]]
        assert all(c["toplam_oran"] / l["piyasa_oranı"] < lo for l in c["ayaklar"]) or len(c["ayaklar"]) == 1
        assert "bağımlılık_düzeltmeli_olasılık" in c and c["bağımlılıklar"]
    # sabit (bugün kaydedilmiş) kupon aynen korunur ve maçları tekrar kullanılmaz
    cs2 = coupons(sels, max_per_league=10, fixed={made[0]["kategori"]: made[0]})
    assert cs2[[c["kategori"] for c in cs2].index(made[0]["kategori"])]["toplam_oran"] == made[0]["toplam_oran"]
    ids2 = [l["match_id"] for c in cs2 if c["durum"] == "üretildi" for l in c["ayaklar"]]
    assert len(ids2) == len(set(ids2))


def test_settle():
    r = {"home_goals": 2, "away_goals": 1, "ht_home_goals": 0, "ht_away_goals": 1, "home_corners": 6, "away_corners": 5, "home_yellow": 2, "away_yellow": 1}
    assert settle("MS 1", r) == 1 and settle("ÇŞ X2", r) == 0 and settle("2,5 Üst", r) == 1 and settle("3,5 Üst", r) == 0
    assert settle("İY 2", r) == 1 and settle("2Y 1,5 Üst", r) == 1 and settle("KG Var", r) == 1
    assert settle("Korner 10,5 Üst", r) == 1 and settle("Kart 3,5 Alt", r) == 1 and settle("Dep 1,5 Üst", r) == 0
    assert settle("MS 1", {"home_goals": float("nan"), "away_goals": 1}) is None


def test_shadow_h21_is_recorded_but_does_not_change_active_probabilities():
    """H21 gölge adayı: hedef = (n·sezon içi + k·önceki sezon)/(n+k); aktif v5g olasılıkları değişmez."""
    import pandas as pd

    from futbol_lab import bulletin, synthetic
    from futbol_lab.sources.football_data import MATCH_STATS

    df = synthetic.generate(seasons=(2021, 2022, 2023), upcoming=9)
    for c in MATCH_STATS:
        df[c] = np.nan
    for c in ("ht_home_goals", "ht_away_goals"):
        df[c] = np.where(df["home_goals"].notna(), 1, np.nan)
    ko = pd.to_datetime(df["kickoff"], utc=True)
    now = ko[df["home_goals"].isna()].min() - pd.Timedelta(hours=3)
    ms = [m for m in bulletin.league_matches(df, now, {}, horizon_days=10) if "olasılıklar" in m]
    assert ms
    m = ms[0]
    sh, st = m["gölge"]["H21"], m["istatistikler"]
    n, cur, prev = sh["sezon_maçı"], st["lig_maç_başı_gol(bu sezon)"], st["önceki_sezon_lig_golü"]
    assert abs(sh["hedef_lig_golü"] - (n * cur + 100 * prev) / (n + 100)) < 0.01
    lam = st["kalibre_toplam_λ"]  # aktif v5g: önceki sezon hedefli
    assert abs(m["olasılıklar"]["2,5 Üst"] - (1 - np.exp(-lam) * (1 + lam + lam ** 2 / 2))) < 0.01
    assert abs(sh["2,5 Üst"] + sh["2,5 Alt"] - 1) < 1e-3
