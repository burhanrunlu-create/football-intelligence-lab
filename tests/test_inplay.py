import numpy as np

from futbol_lab.inplay import LiveModel, segments


def test_segments_split_on_goals_and_reds():
    s = segments([(10, "h"), (50, "a")], [(30, "a")], 90)
    assert [x[:2] for x in s] == [(0, 10), (10, 30), (30, 50), (50, 90)]
    assert s[1][2] == 1 and s[2][3] == -1 and s[3][2] == 0


def test_live_probabilities_follow_score_and_time():
    m = LiveModel(uniform_time=True, use_state=False, use_red=False)
    p0 = m.predict(1.5, 1.1, 0)
    assert abs(p0.sum() - 1) < 1e-9
    late_lead = m.predict(1.5, 1.1, 85, (1, 0))
    assert late_lead[0] > 0.85
    assert np.allclose(m.predict(1.5, 1.1, 90, (0, 0)), [0, 1, 0], atol=1e-9)


def test_fit_learns_red_card_effect():
    rng = np.random.default_rng(0)
    matches = []
    for _ in range(400):
        goals = [(float(t), "h") for t in rng.uniform(0, 90, rng.poisson(1.4))]
        # deplasman 45. dakikada eksik kalır ve ev sahibi ikinci yarıda iki kat gol atar
        goals += [(float(t), "h") for t in rng.uniform(45, 90, rng.poisson(0.7))]
        goals += [(float(t), "a") for t in rng.uniform(0, 90, rng.poisson(1.1))]
        matches.append({"lam_h": 1.4, "lam_a": 1.1, "goals": goals, "reds": [(45.0, "a")], "end": 90.0})
    m = LiveModel(use_state=False).fit(matches)
    assert m.red_mult[1] > 1.2
