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
