import json
import os
import sys
from datetime import datetime, timezone

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research"))
import forward_t1  # noqa: E402

HDR = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,AvgH,AvgD,AvgA\n"
FIX_HDR = "Div,Date,Time,HomeTeam,AwayTeam,AvgH,AvgD,AvgA\n"
TEAMS = ["A", "B", "C", "D", "E", "F"]


def _season():
    rows, day = [], 1
    for i, h in enumerate(TEAMS):
        for j, a in enumerate(TEAMS):
            if h != a and (h, a) not in {("A", "B"), ("C", "D")}:  # bu iki maç henüz oynanmadı
                d = pd.Timestamp("2026-08-01") + pd.Timedelta(days=3 * day)
                hg, ag = (2, 1) if i < j else (1, 1)
                rows.append(f"T1,{d:%d/%m/%Y},19:00,{h},{a},{hg},{ag},H,2.0,3.3,3.8")
                day += 1
    return HDR + "\n".join(rows) + "\n"


FIX = FIX_HDR + "T1,20/12/2026,17:00,A,B,1.9,3.4,4.0\nT1,21/12/2026,17:00,C,D,2.5,3.1,2.9\nI2,20/12/2026,17:00,X,Y,2,3,4\n"
NOW = datetime(2026, 12, 15, 6, 0, tzinfo=timezone.utc)


def test_forward_log_records_real_timestamp_and_never_rewrites(tmp_path):
    s = forward_t1.run(str(tmp_path), now=NOW, texts=[_season(), FIX])
    log = pd.read_csv(tmp_path / "predictions_t1.csv")
    assert len(log) == 2 and set(log["home_team"]) == {"A", "C"}
    assert (log["predicted_at"] == NOW.isoformat(timespec="seconds")).all()
    assert (log["odds_known_by"] == log["predicted_at"]).all()
    first = log.copy()
    later = datetime(2026, 12, 16, 6, 0, tzinfo=timezone.utc)
    forward_t1.run(str(tmp_path), now=later, texts=[_season(), FIX])
    log2 = pd.read_csv(tmp_path / "predictions_t1.csv")
    pd.testing.assert_frame_equal(first, log2)  # ilk tahmin değişmez, tekrar yazılmaz
    runs = pd.read_csv(tmp_path / "runs_t1.csv")
    assert list(runs["new_predictions"]) == [2, 0]
    assert s["sonuçlanan"] == 0


def test_forward_log_scores_after_result_even_if_rescheduled(tmp_path):
    forward_t1.run(str(tmp_path), now=NOW, texts=[_season(), FIX])
    # A-B ertelendi ve 23/12'de 2-0 bitti (tarih fikstürdekinden farklı); C-D henüz oynanmadı
    played = _season() + "T1,23/12/2026,17:00,A,B,2,0,H,1.9,3.4,4.0\n"
    s = forward_t1.run(str(tmp_path), now=datetime(2026, 12, 24, tzinfo=timezone.utc), texts=[played, FIX_HDR])
    assert s["sonuçlanan"] == 1 and "model_rps" in s and "piyasa_rps_aynı_maçlar" in s


def test_forward_log_blocked_on_critical_error(tmp_path):
    bad = _season().replace(",19:00,B,C,", ",19:00,B,B,", 1)
    s = forward_t1.run(str(tmp_path), now=NOW, texts=[bad, FIX])
    assert s["son_çalıştırma"]["status"] == "engellendi" and "K04" in s["son_çalıştırma"]["reasons"]
    log = pd.read_csv(tmp_path / "predictions_t1.csv")
    assert len(log) == 0
    assert json.load(open(tmp_path / "summary_t1.json", encoding="utf-8"))["günlükteki_tahmin"] == 0


def test_untested_leagues_are_labelled():
    from futbol_lab.versions import incumbent_for, incumbent_status
    assert incumbent_status("Premier League") == "kilitli sette sınandı"
    assert incumbent_for("Championship") == "v1"
    assert incumbent_status("Championship").startswith("sınanmadı")


def test_forward_evaluation_metrics_breakdowns_and_missed(tmp_path):
    forward_t1.run(str(tmp_path), now=NOW, texts=[_season(), FIX])
    # A-B oynandı (fikstürde vardı); E-F fikstürde hiç görünmeden oynandı -> kaçırılan
    played = _season() + "T1,23/12/2026,17:00,A,B,0,1,A,1.9,3.4,4.0\nT1,24/12/2026,17:00,E,F,1,1,D,2.1,3.3,3.5\n"
    s = forward_t1.run(str(tmp_path), now=datetime(2026, 12, 25, tzinfo=timezone.utc), texts=[played, FIX_HDR])
    for k in ["rps", "brier", "log_loss", "isabet_1x2", "kalibrasyon", "kırılımlar", "başarısızlık_türleri"]:
        assert k in s
    assert "model_status" in s["kırılımlar"] and "favori_gücü" in s["kırılımlar"]
    assert s["kaçırılan_maçlar"]["kaçırılan"] >= 1
    assert any("E–F" in x for x in s["kaçırılan_maçlar"]["örnekler"])
    log = pd.read_csv(tmp_path / "predictions_t1.csv")
    assert set(["league", "model_status", "data_sha256", "code_commit", "predicted_at"]) <= set(log.columns)


def test_shadow_candidate_logged_and_compared(tmp_path):
    forward_t1.run(str(tmp_path), now=NOW, texts=[_season(), FIX])
    sh = pd.read_csv(tmp_path / "shadow_t1.csv")
    main = pd.read_csv(tmp_path / "predictions_t1.csv")
    assert len(sh) == len(main) and set(sh["model"]) == {"v8"} and set(main["model"]) == {"v1"}
    assert set(sh["model_status"]) == {"gölge (aday, yayınlanmaz)"}
    played = _season() + "T1,23/12/2026,17:00,A,B,0,1,A,1.9,3.4,4.0\n"
    s = forward_t1.run(str(tmp_path), now=datetime(2026, 12, 25, tzinfo=timezone.utc), texts=[played, FIX_HDR])
    assert s["gölge"]["ortak_sonuçlanan"] == 1 and "fark_aday_eksi_yürürlükteki" in s["gölge"]
    sh2 = pd.read_csv(tmp_path / "shadow_t1.csv")
    pd.testing.assert_frame_equal(sh, sh2)  # gölge kayıtları da değişmez
