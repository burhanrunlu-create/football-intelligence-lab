"""Maç verisi şeması ve yükleme yardımcıları."""
from __future__ import annotations

import pandas as pd

REQUIRED_COLUMNS = ["match_id", "league", "season", "kickoff", "home_team", "away_team"]
RESULT_COLUMNS = ["home_goals", "away_goals"]
ODDS_COLUMNS = ["odds_home", "odds_draw", "odds_away"]
# Oranların kaydedildiği gerçek zaman. Kaynakta yoksa BOŞ kalır; asla doldurulmaz.
TIMING_COLUMNS = ["odds_known_at"]
OPTIONAL_COLUMNS = RESULT_COLUMNS + ODDS_COLUMNS + TIMING_COLUMNS

# Bir maç sonucunun ne zaman bilinir hale geldiğine dair çıkarım (kayıt değil):
# başlama saati + 2 saat 15 dakika. Bu değer known_at sütununa YAZILMAZ;
# yalnızca özellik üretiminde "sonuç henüz bilinmiyor olabilir" filtresi olarak kullanılır.
RESULT_AVAILABILITY_LAG = pd.Timedelta(hours=2, minutes=15)

OUTCOME_LABELS = {0: "Ev sahibi kazanır", 1: "Beraberlik", 2: "Deplasman kazanır"}


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Sütun tiplerini standartlaştırır. Eksik değerleri doldurmaz."""
    out = df.copy()
    for col in OPTIONAL_COLUMNS:
        if col not in out.columns:
            out[col] = pd.NA
    for col in ["match_id", "league", "season", "home_team", "away_team"]:
        if col in out.columns:
            out[col] = out[col].astype("object").where(out[col].notna(), None)
            out[col] = out[col].map(lambda v: None if v is None or str(v).strip() == "" else str(v).strip())
    for col in ["kickoff", "odds_known_at"]:
        if col in out.columns:
            out[col + "_raw"] = out[col]
            out[col] = pd.to_datetime(out[col], errors="coerce", utc=True)
    for col in RESULT_COLUMNS + ODDS_COLUMNS:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def load_csv(path_or_buffer) -> pd.DataFrame:
    return normalize(pd.read_csv(path_or_buffer))


def outcome(home_goals, away_goals):
    """0 = ev sahibi, 1 = beraberlik, 2 = deplasman."""
    import numpy as np

    hg = np.asarray(home_goals, dtype=float)
    ag = np.asarray(away_goals, dtype=float)
    return np.where(hg > ag, 0, np.where(hg == ag, 1, 2))
