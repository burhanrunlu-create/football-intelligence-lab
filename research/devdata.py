"""Geliştirme verisi bekçisi: mühürlü kilitli setlerin hiçbir araştırma adımına
(normalizasyon, özellik seçimi, eşik belirleme, model kurma) sızmamasını sağlar.

Kural: araştırma betikleri tam veriyi değil, `development(df)` çıktısını kullanır.
- Mühürlü (açılmamış) her setin maçları ÇIKARILIR.
- Mühürlü setin bulunduğu sezon(lar)ın, ilgili ligdeki TÜM maçları da çıkarılır:
  aynı sezonun sette olmayan maçları (ör. sezon ortası) normalizasyon ya da sezon içi
  ölçekleme yoluyla mühürlü maçlar hakkında bilgi taşıyabilir.
- O sezondan SONRAKİ maçlar da çıkarılır (gelecek bilgisi).
"""
from __future__ import annotations

import json
import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTRY = os.path.join(HERE, "lockbox_registry.json")


def sealed_entries(path: str = REGISTRY) -> list:
    reg = json.load(open(path, encoding="utf-8"))
    return [e for e in reg.values() if e.get("status") == "mühürlü"]


def sealed_cutoffs(path: str = REGISTRY) -> dict:
    """lig kodu (match_id öneki) -> mühürlü verinin başladığı en erken sezon kodu (ör. '20252026')."""
    cut = {}
    for e in sealed_entries(path):
        for mid in e["match_ids"]:
            div, season = mid.split("-")[:2]
            cut[div] = min(cut.get(div, season), season)
    return cut


def development(df: pd.DataFrame, path: str = REGISTRY) -> pd.DataFrame:
    sealed_ids = {m for e in sealed_entries(path) for m in e["match_ids"]}
    cut = sealed_cutoffs(path)
    parts = df["match_id"].str.split("-", n=2, expand=True)
    div, season = parts[0], parts[1]
    late = pd.Series([s >= cut[d] if d in cut else False for d, s in zip(div, season)], index=df.index)
    keep = ~df["match_id"].isin(sealed_ids) & ~late
    out = df[keep].copy()
    assert not out["match_id"].isin(sealed_ids).any()
    return out


def assert_development(df: pd.DataFrame, path: str = REGISTRY) -> None:
    """Bir araştırma çıktısının girdisinde mühürlü veri olmadığını doğrular."""
    sealed_ids = {m for e in sealed_entries(path) for m in e["match_ids"]}
    leak = df["match_id"].isin(sealed_ids)
    if leak.any():
        raise AssertionError(f"Mühürlü veri sızıntısı: {int(leak.sum())} maç")
