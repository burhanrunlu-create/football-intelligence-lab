import numpy as np

from futbol_lab.markets import cards, consistency_errors, first_goal_timing, joint, next_goal


def test_all_targets_are_mutually_consistent():
    j = joint(1.6, 1.1, 0.44)
    errs = consistency_errors(j)
    assert all(v < 1e-6 for v in errs.values()), errs
    assert 0 < j["karşılıklı_gol"] < 1 and j["üst"]["1.5"] > j["üst"]["2.5"] > j["üst"]["3.5"]
    assert j["maç_sonu"][0] > j["maç_sonu"][2]


def test_next_goal_timing_cards_sum_to_one():
    assert abs(next_goal(1.5, 1.1, 30).sum() - 1) < 1e-9
    t = first_goal_timing(1.5, 1.1, np.ones(96) / 96)
    assert abs(sum(t.values()) - 1) < 1e-9
    c = cards(2.0, 2.2)
    assert c["2.5"] > c["4.5"]
