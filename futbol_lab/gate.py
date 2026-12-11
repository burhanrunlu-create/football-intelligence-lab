"""Analiz edilebilirlik puanı ve tahmin kapısı.

Puan, verinin ne kadar zengin olduğunu özetler (0-100). Kapı ise tahmin
üretilip üretilmeyeceğine karar verir. İkisi bilinçli olarak ayrıdır:
kritik bir veri hatası varsa puan 100 olsa bile tahmin üretilmez.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .validation import ValidationReport

WEIGHTS = {
    "sonuç_tamlığı": 0.30,
    "oran_kapsamı": 0.15,
    "oran_zamanı_doğrulanmış": 0.15,
    "geçmiş_derinliği": 0.25,
    "uyarı_yoğunluğu": 0.15,
}
MIN_HISTORY = 10  # bir takımın güvenilir değerlendirme için gereken geçmiş maç sayısı


def analyzability(df: pd.DataFrame, report: ValidationReport, as_of=None) -> dict:
    as_of = pd.Timestamp.now(tz="UTC") if as_of is None else pd.Timestamp(as_of)
    n = max(len(df), 1)
    played = df["home_goals"].notna() & df["away_goals"].notna()
    past = df["kickoff"].notna() & (df["kickoff"] + pd.Timedelta(hours=3) < as_of)
    results_complete = float(played[past].mean()) if past.any() else 0.0

    odds = df[["odds_home", "odds_draw", "odds_away"]].notna().all(axis=1)
    odds_cov = float(odds.mean())
    timed = float((odds & df["odds_known_at"].notna()).sum() / odds.sum()) if odds.any() else 0.0

    teams = pd.concat([df.loc[played, "home_team"], df.loc[played, "away_team"]]).value_counts()
    depth = float(np.clip(teams, 0, MIN_HISTORY).mean() / MIN_HISTORY) if len(teams) else 0.0

    warn_rows = sum(i.count for i in report.warnings)
    warn_density = float(np.clip(1 - warn_rows / (n * 2), 0, 1))

    parts = {
        "sonuç_tamlığı": results_complete,
        "oran_kapsamı": odds_cov,
        "oran_zamanı_doğrulanmış": timed,
        "geçmiş_derinliği": depth,
        "uyarı_yoğunluğu": warn_density,
    }
    score = round(100 * sum(WEIGHTS[k] * v for k, v in parts.items()), 1)
    return {"puan": score, "bileşenler": {k: round(v, 3) for k, v in parts.items()}}


@dataclass
class GateDecision:
    allowed: bool
    reasons: list
    score: float

    def to_dict(self) -> dict:
        return {"tahmin_izni": self.allowed, "gerekçeler": self.reasons, "analiz_edilebilirlik_puanı": self.score}


def prediction_gate(report: ValidationReport, score: dict, min_score: float = 50.0) -> GateDecision:
    """Kritik hata -> her koşulda RED. Puan eşiği yalnızca ek bir şarttır;
    yüksek puan kritik hatayı asla telafi etmez."""
    reasons = []
    if report.has_critical:
        for i in report.critical:
            reasons.append(f"{i.code}: {i.message} ({i.count} satır)")
    if score["puan"] < min_score:
        reasons.append(f"Analiz edilebilirlik puanı {score['puan']} < {min_score}")
    return GateDecision(allowed=not reasons, reasons=reasons, score=score["puan"])


class PredictionBlocked(RuntimeError):
    def __init__(self, decision: GateDecision):
        self.decision = decision
        super().__init__("Tahmin üretimi engellendi: " + "; ".join(decision.reasons))
