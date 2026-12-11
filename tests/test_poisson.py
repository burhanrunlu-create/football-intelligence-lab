import numpy as np
import pandas as pd

from futbol_lab import synthetic
from futbol_lab.poisson import PoissonConfig, PoissonVersion, _score_probs, predict_point_in_time
from futbol_lab.schema import normalize


def test_probabilities_sum_to_one_and_rho_moves_draws():
    p0 = _score_probs(1.3, 1.1, 0.0)
    p1 = _score_probs(1.3, 1.1, -0.1)
    assert abs(p0.sum() - 1) < 1e-9 and abs(p1.sum() - 1) < 1e-9
    assert p1[1] > p0[1]  # negatif rho 0-0 ve 1-1 olasılığını artırır (Dixon-Coles)


def test_point_in_time_no_future_leak():
    df = normalize(synthetic.generate(seasons=(2021, 2022), upcoming=0))
    target = df.sort_values("kickoff").iloc[400]
    a = predict_point_in_time(df, PoissonConfig(), [target.match_id])
    later = df["kickoff"] >= target.kickoff.floor("D")
    df2 = df.copy()
    df2.loc[later, ["home_goals", "away_goals"]] = [9, 0]
    b = predict_point_in_time(df2, PoissonConfig(), [target.match_id])
    np.testing.assert_allclose(a.to_numpy(), b.to_numpy())


def test_poisson_version_interface():
    df = synthetic.generate(seasons=(2021, 2022))
    v = PoissonVersion("t", PoissonConfig())
    f = v.featurize(df)
    up = f.index[f["home_goals"].isna()]
    v.fit(f)
    p = v.predict(f, up)
    assert p.shape == (len(up), 3) and np.allclose(p.sum(1), 1)


def test_ensemble_is_average_of_components():
    from futbol_lab.versions import VERSIONS

    df = synthetic.generate(seasons=(2021, 2022))
    v6 = VERSIONS["v6"]
    f = v6.featurize(df)
    up = f.index[f["home_goals"].isna()]
    v6.fit(f)
    p = v6.predict(f, up)
    pa = v6.a.model.predict_proba(f.loc[up])
    pb = f.loc[up, ["b_p_home", "b_p_draw", "b_p_away"]].to_numpy()
    assert np.allclose(p, (pa + pb) / 2) and np.allclose(p.sum(1), 1)


def test_crowdless_term_only_changes_crowdless_targets():
    df = normalize(synthetic.generate(seasons=(2019, 2020, 2021), upcoming=0))
    late = df.loc[df["kickoff"] > pd.Timestamp("2021-09-01", tz="UTC"), "match_id"].iloc[:5]
    a = predict_point_in_time(df, PoissonConfig(), late)
    b = predict_point_in_time(df, PoissonConfig(crowdless_split=True), late)
    assert not np.allclose(a.to_numpy(), b.to_numpy())  # dönem verisi artık normal ev avantajını bastırmaz
    assert np.allclose(b[["p_home", "p_draw", "p_away"]].sum(axis=1), 1)


def test_home_xi_tracks_recent_home_advantage_drop():
    # Son 120 günde ev sahibi golleri azaltılır: hızlı izleyen ev avantajı bunu daha çok yansıtmalı.
    df = normalize(synthetic.generate(seasons=(2021, 2022), upcoming=0))
    df = df.sort_values("kickoff").reset_index(drop=True)
    target = df.iloc[-1]
    recent = df["kickoff"] >= target.kickoff - pd.Timedelta(days=120)
    df.loc[recent & (df["home_goals"] > 0), "home_goals"] -= 1
    slow = predict_point_in_time(df, PoissonConfig(), [target.match_id])
    fast = predict_point_in_time(df, PoissonConfig(home_xi=0.693 / 60), [target.match_id])
    assert fast["lambda_home"].iloc[0] < slow["lambda_home"].iloc[0]
    assert np.isclose(fast["lambda_away"].iloc[0], slow["lambda_away"].iloc[0])
