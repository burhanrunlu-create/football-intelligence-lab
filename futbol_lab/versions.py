"""Model sürümleri: her sürüm, takım gücü ayarları + girdi listesi + model ayarıdır.

Bir sürüm kilitli sette değerlendirildikten sonra tanımı DEĞİŞTİRİLMEZ;
değişiklik yeni bir sürüm adıyla yapılır.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .evaluation import LockboxRegistry, compare
from .features import FEATURES_BASE, EloConfig, build_features
from .model import FrequencyBaseline, LogisticModel, log_loss, rps
from .schema import normalize, outcome


@dataclass
class ModelVersion:
    name: str
    features: list
    elo: EloConfig = field(default_factory=EloConfig)
    l2: float = 1e-2
    description: str = ""

    def featurize(self, data: pd.DataFrame, target_ids=None) -> pd.DataFrame:
        # target_ids yalnızca arayüz uyumu için: güç/form tüm geçmişten sırayla hesaplanır.
        return build_features(normalize(data), use_odds="none", elo_cfg=self.elo).set_index("match_id")

    def fit(self, feats: pd.DataFrame, train_ids):
        tr = feats.loc[list(train_ids)]
        tr = tr[tr["is_played"]]
        self.model = (FrequencyBaseline() if not self.features else
                      LogisticModel(self.features, l2=self.l2, version=self.name)).fit(tr)
        return self

    def predict(self, feats: pd.DataFrame, ids) -> np.ndarray:
        return self.model.predict_proba(feats.loc[list(ids)])


VERSIONS = {
    "taban": ModelVersion("taban", [], description="Eğitim verisindeki ev/beraberlik/deplasman sıklıkları"),
    "v1": ModelVersion("v1", ["elo_diff"], description="Yalnızca güç farkı (Elo), varsayılan ayarlar"),
    "v2": ModelVersion("v2", FEATURES_BASE, description="Güç farkı + son 5 maç formu, varsayılan Elo"),
    # v3: research/develop_t1.py ile YALNIZCA 2022/23 doğrulama sezonunda seçildi
    # (seçim kuralı: en düşük doğrulama RPS'i). Ön kayıt: research/preregistration_t1_A.md
    "v3": ModelVersion("v3", ["elo_diff"],
                       EloConfig(k=15, home=80, season_carry=1.0, promoted_start="düşenlerin_ortalaması"),
                       description="Güç farkı; K=15, ev avantajı 80, yükselen takım düşenlerin ortalamasıyla başlar"),
}


def market_probs(df: pd.DataFrame, cols) -> np.ndarray:
    o = df[list(cols)].to_numpy(dtype=float)
    inv = 1 / o
    return inv / inv.sum(1, keepdims=True)


def evaluate_versions(registry: LockboxRegistry, data: pd.DataFrame, train_ids, lockbox_ids,
                      incumbent: ModelVersion, challenger: ModelVersion, margin_rps: float, margin_ll: float,
                      purpose: str, seed: int = 0, reservation: str | None = None) -> dict:
    """Kilitli seti tek seferlik açar; iki sürümü aynı maçlarda karşılaştırır.
    Kapanış ve kapanış öncesi piyasa oranları yalnızca REFERANS olarak raporlanır
    (modele girdi değildir)."""
    f_old, f_new = incumbent.featurize(data), challenger.featurize(data)
    played = f_old["is_played"]
    lockbox_ids = [m for m in lockbox_ids if played.get(m, False)]
    incumbent.fit(f_old, train_ids)
    challenger.fit(f_new, train_ids)

    lid = registry.open(lockbox_ids, purpose, reservation=reservation)  # bu noktadan sonra set "kullanılmış" sayılır
    box = f_old.loc[lockbox_ids]
    y = outcome(box["home_goals"], box["away_goals"])
    p_old, p_new = incumbent.predict(f_old, lockbox_ids), challenger.predict(f_new, lockbox_ids)
    weeks = box["kickoff"].dt.strftime("%G-%V").to_numpy()
    out = {
        "kilitli_set": lid, "amaç": purpose, "maç_sayısı": len(lockbox_ids),
        "eski": incumbent.name, "yeni": challenger.name,
        "rps": compare(rps(p_old, y), rps(p_new, y), margin_rps, "RPS", seed=seed, blocks=weeks).to_dict(),
        "log_loss": compare(log_loss(p_old, y), log_loss(p_new, y), margin_ll, "log-loss", seed=seed, blocks=weeks).to_dict(),
    }
    ref = {}
    for label, cols in [("kapanış_öncesi_piyasa", ("odds_home", "odds_draw", "odds_away")),
                        ("kapanış_piyasası", ("close_home", "close_draw", "close_away"))]:
        if all(c in box.columns for c in cols):
            ok = box[list(cols)].notna().all(axis=1).to_numpy()
            if ok.sum() > 0:
                pm = market_probs(box[ok], cols)
                ref[label] = {
                    "maç": int(ok.sum()),
                    "piyasa_rps": round(float(rps(pm, y[ok]).mean()), 5),
                    f"{challenger.name}_rps": round(float(rps(p_new[ok], y[ok]).mean()), 5),
                    f"{incumbent.name}_rps": round(float(rps(p_old[ok], y[ok]).mean()), 5),
                    "fark_yeni_eksi_piyasa": compare(rps(pm, y[ok]), rps(p_new[ok], y[ok]), margin_rps, "RPS", seed=seed,
                                                     blocks=weeks[ok]).to_dict(),
                }
    out["piyasa_referansı"] = ref
    out["_maç_bazında"] = pd.DataFrame({"match_id": lockbox_ids, "league": box["league"].to_numpy(),
                                        "rps_eski": rps(p_old, y), "rps_yeni": rps(p_new, y)})
    return out


from .poisson import PoissonConfig, PoissonVersion  # noqa: E402

# v4: research/develop_v4_t1.py ile YALNIZCA 2022/23 doğrulama sezonunda 12 ayar arasından seçildi.
# Ön kayıt: research/preregistration_t1_B.md
VERSIONS["v4"] = PoissonVersion(
    "v4", PoissonConfig(xi=0.0015, l2=2.0, rho=0.0),
    description="Gol sayısına dayalı Poisson; zaman ağırlıklı (yarı ömür ≈ 460 gün), her maç günü yeniden kurulur")

# v5: v4 + seyircisiz dönem için ayrı ev avantajı terimi + yükselen takımın düşenlerin ortalamasına
# çekilmesi. Yeni ayar YOK (ξ ve ceza v4'ten). Gerekçe: research/FINDINGS.md, beş lig teşhisi.
VERSIONS["v5"] = PoissonVersion(
    "v5", PoissonConfig(xi=0.0015, l2=2.0, rho=0.0, promoted_prior=True, crowdless_split=True),
    description="v4 + seyircisiz dönem ev avantajı terimi + yükselen takım önseli")


class EnsembleVersion:
    """İki sürümün olasılıklarının eşit ağırlıklı ortalaması (ağırlık ayarı yok)."""

    features: list = []

    def __init__(self, name: str, a: ModelVersion, b, description: str = ""):
        self.name, self.a, self.b, self.description = name, a, b, description

    def featurize(self, data: pd.DataFrame, target_ids=None) -> pd.DataFrame:
        fa = self.a.featurize(data)
        fb = self.b.featurize(data, target_ids)[["p_home", "p_draw", "p_away"]]
        return fa.join(fb.rename(columns=lambda c: "b_" + c))

    def fit(self, feats: pd.DataFrame, train_ids=None):
        if train_ids is None:
            train_ids = feats.index[feats["is_played"]]
        self.a.fit(feats, train_ids)
        self.model = self
        return self

    def predict_proba(self, rows: pd.DataFrame) -> np.ndarray:
        pa = self.a.model.predict_proba(rows)
        pb = rows[["b_p_home", "b_p_draw", "b_p_away"]].to_numpy(float)
        return (pa + pb) / 2

    def predict(self, feats: pd.DataFrame, ids) -> np.ndarray:
        return self.predict_proba(feats.loc[list(ids)])


VERSIONS["v6"] = EnsembleVersion("v6", ModelVersion("v1", ["elo_diff"]), VERSIONS["v5"],
                                 description="v1 ve v5 olasılıklarının eşit ağırlıklı ortalaması")


class DynamicsVersion(ModelVersion):
    """ModelVersion + futbol_lab.dynamics özellikleri (yalnızca geçmiş maçlardan).
    Eğitimde eksik özellikli satırlar dışlanır, tahminde eksik değer eğitim ortalamasıyla doldurulur
    (LogisticModel davranışı). Veride hiç bulunmayan bir özellik (ör. şut verisi olmayan kaynak)
    o eğitimde kullanılmaz ve `dropped` listesine yazılır."""

    def featurize(self, data: pd.DataFrame, target_ids=None) -> pd.DataFrame:
        from .dynamics import build_dynamics
        d = normalize(data)
        base = build_features(d, use_odds="none", elo_cfg=self.elo).set_index("match_id")
        return base.join(build_dynamics(d))

    def fit(self, feats: pd.DataFrame, train_ids):
        tr = feats.loc[list(train_ids)]
        tr = tr[tr["is_played"]]
        use = [f for f in self.features if f in tr.columns and tr[f].notna().any()]
        self.dropped = [f for f in self.features if f not in use]
        self.model = LogisticModel(use, l2=self.l2, version=self.name).fit(tr)
        return self


# v8 (ön kayıt: research/preregistration_multi_E.md). Geliştirmede (2021/22–2025/26, 6 lig) v6'dan
# her sezon ve her ligde daha iyiydi: −0,00066 RPS [−0,00089; −0,00041] (research/results/model_diagnostics.json).
VERSIONS["v1s"] = DynamicsVersion("v1s", ["elo_diff", "sot_share_diff", "finish_luck_diff"],
                                  description="Güç farkı + son 10 maçın isabetli şut payı farkı + bitiricilik şansı farkı")
VERSIONS["v8"] = EnsembleVersion("v8", VERSIONS["v1s"], VERSIONS["v5"],
                                 description="v1s ve v5 olasılıklarının eşit ağırlıklı ortalaması")

# Yürürlükteki sürüm. Değişiklik yalnızca ön kayıtlı bir kilitli set sonucuyla ve yalnızca o
# değerlendirmenin kapsadığı liglerde yapılır.
#  - Süper Lig: v1. Kilitli set A'da v3 kötü (research/results/lockbox_t1_A.json); B'de v4 belirsiz
#    (lockbox_t1_B.json). v6 Süper Lig'de test edilmedi.
#  - Beş büyük lig: v6. Kilitli set D'de DAHA İYİ (RPS −0,00069, %90 aralık [−0,00122; −0,00014];
#    research/results/lockbox_multi_D.json).
INCUMBENT = "v1"  # bilinmeyen lig ve sentetik veri için varsayılan
INCUMBENT_BY_LEAGUE = {
    "Süper Lig": "v1",
    # Kilitli set E (2025/26, 1752 maç, ön kayıt 1297464): v8 − v6 RPS −0,00065 [−0,00122; −0,00007] → DAHA İYİ.
    "Premier League": "v8", "La Liga": "v8", "Serie A": "v8", "Bundesliga": "v8", "Ligue 1": "v8",
}


def incumbent_for(league) -> str:
    return INCUMBENT_BY_LEAGUE.get(str(league), INCUMBENT)


def incumbent_status(league) -> str:
    """Bu ligdeki sürüm kilitli sette sınanarak mı seçildi, yoksa varsayılan mı?"""
    if str(league) in INCUMBENT_BY_LEAGUE:
        return "kilitli sette sınandı"
    return "sınanmadı (varsayılan sürüm)"
