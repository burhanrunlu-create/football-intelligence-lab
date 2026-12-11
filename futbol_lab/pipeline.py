"""Uçtan uca akış: doğrula → kapı → özellik → tahmin; ve sürüm deneyi."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .anomaly import detection_metrics, inject_errors, score_anomalies, threshold_table
from .evaluation import LockboxRegistry, LockboxReuseError, evaluate_on_lockbox
from .features import FEATURES_BASE, build_features, is_played
from .gate import PredictionBlocked, analyzability, prediction_gate
from .model import FrequencyBaseline, LogisticModel
from .schema import OUTCOME_LABELS, normalize
from .validation import validate


def check(df_raw: pd.DataFrame, as_of=None, min_score: float = 50.0) -> dict:
    df = normalize(df_raw)
    report = validate(df, as_of=as_of)
    score = analyzability(df, report, as_of=as_of)
    gate = prediction_gate(report, score, min_score=min_score)
    return {"df": df, "report": report, "score": score, "gate": gate}


def predict_upcoming(df_raw: pd.DataFrame, as_of=None, min_score: float = 50.0, version_name: str | None = None) -> dict:
    """Kapı kapalıysa PredictionBlocked fırlatır; puan ne olursa olsun."""
    c = check(df_raw, as_of=as_of, min_score=min_score)
    if not c["gate"].allowed:
        raise PredictionBlocked(c["gate"])
    from .versions import VERSIONS, incumbent_for

    df = c["df"]
    leagues = df.loc[df["home_goals"].isna() & df["away_goals"].isna(), "league"].dropna().unique()
    parts = []
    for league in leagues:
        version = VERSIONS[version_name or incumbent_for(league)]
        sub = df[df["league"] == league]
        upcoming_ids = sub.loc[sub["home_goals"].isna() & sub["away_goals"].isna(), "match_id"]
        feats = version.featurize(sub, upcoming_ids).reset_index()
        target = feats["home_goals"].isna() & feats["away_goals"].isna()
        version.fit(feats.set_index("match_id"), feats.loc[feats["is_played"], "match_id"])
        p = version.model.predict_proba(feats[target].set_index("match_id"))
        cols = [c_ for c_ in ["match_id", "league", "kickoff", "home_team", "away_team", "history_home", "history_away", "odds_timing"]
                if c_ in feats.columns]
        part = feats.loc[target, cols].copy()
        for k, lab in OUTCOME_LABELS.items():
            part[lab] = np.round(p[:, k], 3)
        part["model"] = version.name
        parts.append(part)
    if not parts:
        return {"check": c, "predictions": pd.DataFrame()}
    out = pd.concat(parts)
    return {"check": c, "predictions": out.reset_index(drop=True)}


def version_experiment(df_raw: pd.DataFrame, registry: LockboxRegistry | None = None, margin: float = 0.002) -> dict:
    """Örnek sürüm yönetimi: her sürüm karşılaştırması AYRI ve yeni bir kilitli setle.

    sezonlar: [eğitim ...] [kilitli set A] [kilitli set B]
      - v1 (Elo) vs sıklık tabanı  -> kilitli set A
      - v2 (Elo+form) vs v1        -> kilitli set B (A'yı tekrar kullanmak engellenir)
    """
    registry = registry or LockboxRegistry()
    feats = build_features(normalize(df_raw))
    feats = feats[feats["is_played"]]
    seasons = sorted(feats["season"].unique())
    if len(seasons) < 3:
        raise ValueError("Deney için en az 3 sezon gerekir (eğitim + iki ayrı kilitli set).")
    train = feats[feats["season"].isin(seasons[:-2])]
    box_a = feats[feats["season"] == seasons[-2]]
    box_b = feats[feats["season"] == seasons[-1]]

    base = FrequencyBaseline().fit(train)
    v1 = LogisticModel(["elo_diff"], version="v1").fit(train)
    res = {"eğitim_sezonları": seasons[:-2], "kilitli_set_A": seasons[-2], "kilitli_set_B": seasons[-1]}
    res["v1_vs_taban"] = evaluate_on_lockbox(registry, box_a, base, v1, margin, "v1 vs taban")

    # v2 geliştirilirken A artık "görülmüş" veridir: eğitime eklenebilir, test için kullanılamaz.
    train2 = pd.concat([train, box_a])
    v1b = LogisticModel(["elo_diff"], version="v1").fit(train2)
    v2 = LogisticModel(FEATURES_BASE, version="v2").fit(train2)
    try:
        evaluate_on_lockbox(registry, box_a, v1b, v2, margin, "v2 vs v1 (A tekrar)")
        res["tekrar_kullanım_engeli"] = "ÇALIŞMADI"
    except LockboxReuseError as e:
        res["tekrar_kullanım_engeli"] = f"çalıştı: {e}"
    res["v2_vs_v1"] = evaluate_on_lockbox(registry, box_b, v1b, v2, margin, "v2 vs v1")
    return res


def anomaly_experiment(df_raw: pd.DataFrame, rate: float = 0.03, seed: int = 1, max_false_alarm: float = 0.01) -> dict:
    """Eşik, verinin ilk yarısında (zaman sırasıyla) seçilir; yakalama ve yanlış
    alarm oranları, eşiğin hiç görmediği ikinci yarıda raporlanır."""
    df = normalize(df_raw)
    df = df[is_played(df)].sort_values("kickoff").reset_index(drop=True)
    bad, labels = inject_errors(df, rate=rate, seed=seed)
    feats = build_features(bad, use_odds="none").set_index("match_id").loc[bad["match_id"]].reset_index()
    scores = score_anomalies(feats)["puan"]
    scores.index = bad.index
    half = len(bad) // 2
    tune, held = bad.index[:half], bad.index[half:]
    table = threshold_table(scores[tune], labels[tune], thresholds=np.round(np.arange(1.5, 10.01, 0.25), 2))
    ok = [r for r in table if r["yanlış_alarm_oranı"] <= max_false_alarm]
    chosen = max(ok, key=lambda r: (r["yakalama_oranı"], -r["eşik"]))["eşik"] if ok else table[-1]["eşik"]
    return {
        "eklenen_hata": int((labels != "temiz").sum()), "satır": len(bad),
        "yanlış_alarm_bütçesi": max_false_alarm,
        "seçilen_eşik": chosen,
        "ayarlama_yarısı": detection_metrics(scores[tune], labels[tune], chosen),
        "bağımsız_değerlendirme_yarısı": detection_metrics(scores[held], labels[held], chosen),
        "eşik_tablosu_bağımsız_yarı": threshold_table(scores[held], labels[held]),
    }
