"""Veri doğrulama: kritik hatalar ve uyarılar.

Kritik hata = bu veriyle üretilen her tahmin güvenilmez olur. Kritik hata
varsa tahmin üretimi, analiz edilebilirlik puanı ne olursa olsun durdurulur
(bkz. gate.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .schema import REQUIRED_COLUMNS

CRITICAL = "KRİTİK"
WARNING = "UYARI"


@dataclass
class Issue:
    code: str
    severity: str
    message: str
    match_ids: list = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.match_ids) if self.match_ids else 1

    def to_dict(self) -> dict:
        return {
            "kod": self.code,
            "önem": self.severity,
            "açıklama": self.message,
            "etkilenen_satır": self.count,
            "örnek_maçlar": [str(m) for m in self.match_ids[:5]],
        }


@dataclass
class ValidationReport:
    issues: list
    n_rows: int

    @property
    def critical(self) -> list:
        return [i for i in self.issues if i.severity == CRITICAL]

    @property
    def warnings(self) -> list:
        return [i for i in self.issues if i.severity == WARNING]

    @property
    def has_critical(self) -> bool:
        return bool(self.critical)

    def to_dict(self) -> dict:
        return {
            "satır_sayısı": self.n_rows,
            "kritik_hata_sayısı": len(self.critical),
            "uyarı_sayısı": len(self.warnings),
            "sorunlar": [i.to_dict() for i in self.issues],
        }


def _ids(df: pd.DataFrame, mask) -> list:
    mask = np.asarray(mask, dtype=bool)
    return df.loc[mask, "match_id"].fillna("<boş>").tolist()


def validate(df: pd.DataFrame, as_of: pd.Timestamp | None = None) -> ValidationReport:
    """Normalize edilmiş maç tablosunu denetler.

    as_of: analizin yapıldığı an (UTC). Bu andan sonra başlayacak bir maçın
    skoru varsa veri geleceği "biliyor" demektir; kritik hatadır.
    """
    issues: list[Issue] = []
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        issues.append(Issue("K01", CRITICAL, f"Zorunlu sütun eksik: {', '.join(missing_cols)}"))
        return ValidationReport(issues, len(df))

    as_of = pd.Timestamp.now(tz="UTC") if as_of is None else pd.Timestamp(as_of)
    if as_of.tzinfo is None:
        as_of = as_of.tz_localize("UTC")

    key_missing = df[["match_id", "home_team", "away_team", "league", "season"]].isna().any(axis=1)
    if key_missing.any():
        issues.append(Issue("K02", CRITICAL, "Kimlik alanlarından biri boş (maç no, lig, sezon, takım).", _ids(df, key_missing)))

    dup = df["match_id"].notna() & df["match_id"].duplicated(keep=False)
    if dup.any():
        issues.append(Issue("K03", CRITICAL, "Aynı maç numarası birden fazla satırda.", _ids(df, dup)))

    same = df["home_team"].notna() & (df["home_team"] == df["away_team"])
    if same.any():
        issues.append(Issue("K04", CRITICAL, "Takım kendisiyle eşleşmiş.", _ids(df, same)))

    bad_kick = df["kickoff"].isna()
    if bad_kick.any():
        issues.append(Issue("K05", CRITICAL, "Başlama zamanı okunamıyor veya boş.", _ids(df, bad_kick)))

    hg, ag = df["home_goals"], df["away_goals"]
    has_score = hg.notna() | ag.notna()
    half_score = hg.notna() ^ ag.notna()
    if half_score.any():
        issues.append(Issue("K06", CRITICAL, "Skorun yalnızca bir tarafı girilmiş.", _ids(df, half_score)))
    bad_goals = (hg.notna() & ((hg < 0) | (hg % 1 != 0))) | (ag.notna() & ((ag < 0) | (ag % 1 != 0)))
    if bad_goals.any():
        issues.append(Issue("K07", CRITICAL, "Gol sayısı negatif veya tam sayı değil.", _ids(df, bad_goals)))

    future_score = has_score & df["kickoff"].notna() & (df["kickoff"] > as_of)
    if future_score.any():
        issues.append(Issue("K08", CRITICAL, "Henüz oynanmamış maçın skoru var (gelecek bilgisi sızmış).", _ids(df, future_score)))

    leak = df["odds_known_at"].notna() & df["kickoff"].notna() & (df["odds_known_at"] > df["kickoff"])
    if leak.any():
        issues.append(Issue("K09", CRITICAL, "Oranlar maç başladıktan sonra kaydedilmiş; maç öncesi bilgi olarak kullanılamaz.", _ids(df, leak)))

    odds = df[["odds_home", "odds_draw", "odds_away"]]
    bad_odds = (odds.notna() & (odds <= 1.0)).any(axis=1)
    if bad_odds.any():
        issues.append(Issue("K10", CRITICAL, "Oran 1.00 veya altında (geçersiz).", _ids(df, bad_odds)))

    valid = df["kickoff"].notna() & df["home_team"].notna() & df["away_team"].notna()
    if valid.any():
        long = pd.concat([
            pd.DataFrame({"team": df.loc[valid, "home_team"], "day": df.loc[valid, "kickoff"].dt.floor("D"), "match_id": df.loc[valid, "match_id"]}),
            pd.DataFrame({"team": df.loc[valid, "away_team"], "day": df.loc[valid, "kickoff"].dt.floor("D"), "match_id": df.loc[valid, "match_id"]}),
        ])
        long = long.drop_duplicates()
        clash = long.duplicated(["team", "day"], keep=False)
        if clash.any():
            ids = sorted(set(long.loc[clash, "match_id"].fillna("<boş>")))
            issues.append(Issue("K11", CRITICAL, "Bir takım aynı gün birden fazla maçta görünüyor.", ids))

    # --- Uyarılar -------------------------------------------------------
    played_no_score = df["kickoff"].notna() & (df["kickoff"] + pd.Timedelta(hours=3) < as_of) & ~has_score
    if played_no_score.any():
        issues.append(Issue("U01", WARNING, "Oynanmış görünen maçın skoru yok (eğitim verisinde boşluk).", _ids(df, played_no_score)))

    no_odds = odds.isna().any(axis=1)
    if no_odds.any():
        issues.append(Issue("U02", WARNING, "Oran bilgisi eksik.", _ids(df, no_odds)))

    unknown_timing = odds.notna().all(axis=1) & df["odds_known_at"].isna()
    if unknown_timing.any():
        issues.append(Issue(
            "U03", WARNING,
            "Oranların ne zaman kaydedildiği bilinmiyor. Bu bilgi uydurulmaz; "
            "bu oranlar varsayılan olarak model girdisi yapılmaz.",
            _ids(df, unknown_timing),
        ))

    full_odds = odds.notna().all(axis=1) & ~bad_odds
    if full_odds.any():
        overround = (1.0 / odds[full_odds]).sum(axis=1)
        odd_margin = (overround < 0.98) | (overround > 1.35)
        if odd_margin.any():
            issues.append(Issue("U04", WARNING, "Bahis marjı olağan aralığın dışında (0.98–1.35).", df.loc[full_odds].loc[odd_margin, "match_id"].tolist()))

    extreme = has_score & ((hg + ag) > 10)
    if extreme.any():
        issues.append(Issue("U05", WARNING, "Toplam gol 10'un üzerinde; giriş hatası olabilir.", _ids(df, extreme)))

    if "match_status" in df.columns:
        forfeit = df["match_status"].eq("hükmen")
        if forfeit.any():
            issues.append(Issue(
                "U06", WARNING,
                "Hükmen sonuç (sahada oynanmamış). Takım gücü, form, eğitim ve değerlendirme hesaplarına alınmaz.",
                _ids(df, forfeit),
            ))

    return ValidationReport(issues, len(df))
