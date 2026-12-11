import json

import numpy as np
import pandas as pd
import pytest

from futbol_lab import pipeline, synthetic, web_api
from futbol_lab.evaluation import LockboxRegistry, LockboxReuseError, compare
from futbol_lab.features import build_features
from futbol_lab.gate import PredictionBlocked, analyzability, prediction_gate
from futbol_lab.schema import normalize
from futbol_lab.validation import validate


@pytest.fixture(scope="module")
def data():
    return synthetic.generate()


@pytest.fixture(scope="module")
def as_of(data):
    return pd.to_datetime(data["kickoff"], utc=True).iloc[-9] - pd.Timedelta(days=1)


# --- Kritik hata -> tahmin yok, puandan bağımsız --------------------------

def test_clean_data_allows_prediction(data, as_of):
    r = pipeline.predict_upcoming(data, as_of=as_of)
    assert len(r["predictions"]) == 9
    p = r["predictions"][["Ev sahibi kazanır", "Beraberlik", "Deplasman kazanır"]].sum(axis=1)
    assert np.allclose(p, 1, atol=0.01)


@pytest.mark.parametrize("corrupt,code", [
    (lambda d: d.assign(match_id=d["match_id"].where(d.index != 5, d.loc[4, "match_id"])), "K03"),
    (lambda d: d.assign(away_team=d["away_team"].where(d.index != 5, d.loc[5, "home_team"])), "K04"),
    (lambda d: d.assign(kickoff=d["kickoff"].where(d.index != 5, "bozuk-tarih")), "K05"),
    (lambda d: d.assign(home_goals=d["home_goals"].where(d.index != 5, -1)), "K07"),
    (lambda d: d.assign(odds_home=d["odds_home"].where(d.index != 5, 0.9)), "K10"),
])
def test_single_critical_error_blocks_despite_high_score(data, as_of, corrupt, code):
    bad = corrupt(data.copy())
    c = pipeline.check(bad, as_of=as_of)
    assert c["score"]["puan"] >= 70, "puan yüksek kalmalı ki testin anlamı olsun"
    assert any(i.code == code for i in c["report"].critical)
    assert not c["gate"].allowed
    with pytest.raises(PredictionBlocked):
        pipeline.predict_upcoming(bad, as_of=as_of)


def test_gate_ignores_perfect_score_when_critical(data, as_of):
    df = normalize(data)
    df.loc[3, "away_team"] = df.loc[3, "home_team"]
    rep = validate(df, as_of=as_of)
    assert not prediction_gate(rep, {"puan": 100.0}).allowed


def test_future_score_and_post_kickoff_odds_are_critical(data, as_of):
    d = data.copy()
    last = d.index[-1]
    d.loc[last, ["home_goals", "away_goals"]] = [1, 0]  # henüz oynanmamış maçın skoru
    d.loc[len(d) - 20, "odds_known_at"] = (pd.Timestamp(d.loc[len(d) - 20, "kickoff"]) + pd.Timedelta(hours=1)).isoformat()
    codes = {i.code for i in pipeline.check(d, as_of=as_of)["report"].critical}
    assert {"K08", "K09"} <= codes


# --- known_at uydurulmaz --------------------------------------------------

def test_missing_known_at_is_never_filled(data):
    df = normalize(data)
    before = df["odds_known_at"].isna().sum()
    feats = build_features(df)
    assert before > 0
    assert feats["odds_known_at"].isna().sum() == before
    unknown = feats["odds_timing"] == "bilinmiyor"
    assert unknown.sum() == before
    assert feats.loc[unknown, "mkt_p_home"].isna().all()  # zamanı bilinmeyen oran modele girmez
    assert feats.loc[~unknown, "mkt_p_home"].notna().all()


def test_features_use_only_prior_results(data):
    df = normalize(data)
    f1 = build_features(df)
    df2 = df.copy()
    target = f1.iloc[500]
    later = df2["kickoff"] >= target["kickoff"]
    df2.loc[later & df2["home_goals"].notna(), ["home_goals", "away_goals"]] = [9, 0]
    f2 = build_features(df2)
    row1 = f1[f1.match_id == target.match_id].iloc[0]
    row2 = f2[f2.match_id == target.match_id].iloc[0]
    assert row1.elo_diff == row2.elo_diff and row1.form_gd_diff == row2.form_gd_diff


# --- Kilitli test seti tek kullanımlık ----------------------------------

def test_lockbox_cannot_be_reused(tmp_path):
    reg = LockboxRegistry(str(tmp_path / "r.json"))
    reg.open(["a", "b", "c"], "v1")
    with pytest.raises(LockboxReuseError):
        reg.open(["a", "b", "c"], "v2")
    with pytest.raises(LockboxReuseError):  # kısmi örtüşme de yasak
        reg.open(["c", "d"], "v2")
    reg2 = LockboxRegistry(str(tmp_path / "r.json"))  # kalıcı
    with pytest.raises(LockboxReuseError):
        reg2.open(["a", "b", "c"], "v3")


def test_version_experiment_uses_fresh_lockbox(data):
    res = pipeline.version_experiment(data)
    assert res["tekrar_kullanım_engeli"].startswith("çalıştı")
    assert res["v1_vs_taban"]["kilitli_set"] != res["v2_vs_v1"]["kilitli_set"]


# --- Anlamlı fark yok != kötüleşme yok -----------------------------------

def test_noisy_small_sample_is_inconclusive_not_ok():
    rng = np.random.default_rng(0)
    old = rng.uniform(0, 0.5, 40)
    e = rng.normal(0.0, 0.05, 40)
    new = old + (e - e.mean())  # ortalama fark tam 0, ama örnek küçük ve gürültülü
    c = compare(old, new, margin=0.002)
    assert c.ci_low < 0 < c.ci_high  # klasik testte "anlamlı fark yok"
    assert c.verdict == "BELİRSİZ"


def test_tight_estimate_supports_non_inferiority():
    rng = np.random.default_rng(1)
    old = rng.uniform(0, 0.5, 5000)
    new = old + rng.normal(0.0, 0.01, 5000)
    assert compare(old, new, margin=0.002).verdict == "KÖTÜLEŞME YOK (pay içinde)"


def test_clear_degradation_detected():
    rng = np.random.default_rng(2)
    old = rng.uniform(0, 0.5, 2000)
    assert compare(old, old + 0.02 + rng.normal(0, 0.01, 2000), margin=0.002).verdict.startswith("KÖTÜLEŞME (pratikte")


# --- Anomali: yakalama ve yanlış alarm birlikte --------------------------

def test_anomaly_reports_both_rates(data):
    r = pipeline.anomaly_experiment(data)
    m = r["bağımsız_değerlendirme_yarısı"]
    assert {"yakalama_oranı", "yanlış_alarm_oranı", "kesinlik"} <= set(m)
    assert m["temiz_satır"] > 0 and m["hatalı_satır"] > 0
    assert m["yakalama_oranı"] > 0.5
    assert m["yanlış_alarm_oranı"] < 0.1


# --- Web API -----------------------------------------------------------------

def test_web_api_roundtrip(data, as_of):
    out = json.loads(web_api.run_check(data.to_csv(index=False), as_of=str(as_of)))
    assert out["kapı"]["tahmin_izni"] is True and len(out["tahminler"]) == 9
    bad = data.copy()
    bad.loc[2, "home_goals"] = -3
    out = json.loads(web_api.run_check(bad.to_csv(index=False), as_of=str(as_of)))
    assert out["kapı"]["tahmin_izni"] is False and out["tahminler"] is None
    exp = json.loads(web_api.run_experiments(data.to_csv(index=False)))
    again = json.loads(web_api.run_experiments(data.to_csv(index=False), json.dumps(exp["defter"])))
    assert "sürüm_deneyi_hatası" in again  # aynı kilitli setlerle tekrar çalıştırma reddedilir


def test_analyzability_counts_unknown_timing(data, as_of):
    df = normalize(data)
    s = analyzability(df, validate(df, as_of=as_of), as_of=as_of)
    assert s["bileşenler"]["oran_zamanı_doğrulanmış"] < 0.5


def test_reserved_lockbox_only_opens_with_its_reservation():
    reg = LockboxRegistry()
    key = reg.reserve(["x", "y"], "v4 için")
    with pytest.raises(LockboxReuseError):
        reg.open(["x", "y"], "rastgele deneme")
    with pytest.raises(LockboxReuseError):
        reg.open(["y", "z"], "kısmi örtüşme")
    reg.open(["x", "y"], "v4 vs v1", reservation=key)
    with pytest.raises(LockboxReuseError):
        reg.open(["x", "y"], "tekrar")
