import json
import os
import sys

import numpy as np
import pandas as pd

from futbol_lab import synthetic
from futbol_lab.dynamics import build_dynamics
from futbol_lab.schema import normalize

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "research"))


def _data():
    df = normalize(synthetic.generate(seasons=(2021, 2022), upcoming=0))
    df["home_sot"], df["away_sot"] = df["home_goals"] + 3, df["away_goals"] + 2
    df["ht_home_goals"], df["ht_away_goals"] = df["home_goals"] // 2, df["away_goals"] // 2
    return df


def test_dynamics_use_only_past_matches():
    df = _data().sort_values("kickoff").reset_index(drop=True)
    target = df.iloc[500]
    a = build_dynamics(df).loc[target.match_id]
    later = df["kickoff"] >= target.kickoff  # aynı gün daha erken bitmiş maçlar meşru olarak kullanılabilir
    df2 = df.copy()
    df2.loc[later, ["home_goals", "away_goals", "home_sot", "away_sot", "ht_home_goals", "ht_away_goals"]] = [9, 0, 30, 0, 5, 0]
    b = build_dynamics(df2).loc[target.match_id]
    pd.testing.assert_series_equal(a, b)


def test_dynamics_windows_and_groups_exist():
    from futbol_lab.dynamics import GROUPS
    f = build_dynamics(_data())
    for cols in GROUPS.values():
        assert all(c in f.columns for c in cols)


def test_development_excludes_sealed_seasons(tmp_path):
    from devdata import assert_development, development
    reg = {"x": {"status": "mühürlü", "match_ids": ["E0-20252026-20250901-A-B"]},
           "y": {"status": "açıldı", "match_ids": ["E0-20232024-20230901-A-B"]}}
    p = tmp_path / "r.json"
    p.write_text(json.dumps(reg))
    df = pd.DataFrame({"match_id": ["E0-20242025-20250101-A-B", "E0-20252026-20251201-C-D",
                                    "E0-20262027-20261001-A-B", "T1-20252026-20251201-A-B"]})
    out = development(df, str(p))
    # Mühürlü sezonun sette olmayan maçı ve sonraki sezon da çıkarılır; başka lig etkilenmez.
    assert out["match_id"].tolist() == ["E0-20242025-20250101-A-B", "T1-20252026-20251201-A-B"]
    try:
        assert_development(pd.DataFrame({"match_id": ["E0-20252026-20250901-A-B"]}), str(p))
        raise RuntimeError("sızıntı yakalanmadı")
    except AssertionError:
        pass


def test_football_data_keeps_post_match_stats_separate():
    from futbol_lab.sources import football_data as fd
    csv = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,HTHG,HTAG,HS,AS,HST,AST,HR,AR,AvgH,AvgD,AvgA\n" \
          "E0,10/08/2024,15:00,A,B,2,1,1,0,10,8,5,3,0,1,2.0,3.4,3.8\n"
    out = fd.convert(csv, "2024/2025")
    assert out.loc[0, "home_sot"] == 5 and out.loc[0, "away_red"] == 1 and out.loc[0, "ht_home_goals"] == 1
    assert np.isnan(out.loc[0, "home_corners"])
