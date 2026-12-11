"""Model sürümlerinin dürüst karşılaştırılması.

İki kural kodla zorlanır:

1. Kilitli test seti tek kullanımlıktır. Bir kilitli set açılıp bir
   karşılaştırmada kullanıldıktan sonra başka bir model sürümü için tekrar
   kullanılamaz (`LockboxReuseError`). Yeni sürüm, daha önce hiç açılmamış
   yeni bir kilitli setle (ör. sonraki dönemin maçları) değerlendirilir.

2. "Anlamlı kötüleşme bulunamadı" ≠ "kötüleşme yok". Yeni sürümün eskisinden
   kötü olmadığı ancak önceden belirlenmiş bir tolerans payına (margin) göre
   yapılan bir eşdeğerlik-altı-olmama (non-inferiority) testiyle söylenebilir.
   Güven aralığı payı aşıyorsa sonuç "belirsiz"dir, "sorun yok" değildir.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .model import log_loss, rps
from .schema import outcome


class LockboxReuseError(RuntimeError):
    pass


def lockbox_id(match_ids) -> str:
    return hashlib.sha256("|".join(sorted(map(str, match_ids))).encode()).hexdigest()[:16]


class LockboxRegistry:
    """Kilitli setlerin kullanım defteri (JSON dosyası veya bellek)."""

    def __init__(self, path: str | None = None):
        self.path = path
        self.entries: dict = {}
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                self.entries = json.load(fh)

    def _save(self):
        if self.path:
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump(self.entries, fh, ensure_ascii=False, indent=2)

    def overlaps(self, match_ids, exclude: str | None = None) -> list:
        ids = set(map(str, match_ids))
        return [k for k, v in self.entries.items() if k != exclude and ids & set(v["match_ids"])]

    def reserve(self, match_ids, purpose: str) -> str:
        """Bir seti gelecekteki ön kayıtlı bir değerlendirme için MÜHÜRLER.
        Mühürlü sete, yalnızca `open(..., reservation=<anahtar>)` ile erişilebilir."""
        lid = "mühür:" + lockbox_id(match_ids)
        ov = self.overlaps(match_ids)
        if ov:
            raise LockboxReuseError(f"Mühürlenecek set mevcut setlerle ({', '.join(ov)}) maç paylaşıyor.")
        self.entries[lid] = {
            "status": "mühürlü", "purpose": purpose,
            "opened_at": None, "reserved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "match_ids": sorted(map(str, match_ids)),
        }
        self._save()
        return lid

    def open(self, match_ids, purpose: str, reservation: str | None = None) -> str:
        lid = lockbox_id(match_ids)
        if lid in self.entries:
            prev = self.entries[lid]
            raise LockboxReuseError(
                f"Kilitli set {lid} daha önce açıldı ({prev['purpose']}, {prev['opened_at']}). "
                "Aynı set başka bir model sürümü için kullanılamaz; yeni ve hiç açılmamış bir set gerekir."
            )
        if reservation is not None:
            res = self.entries.get(reservation)
            if not res or res.get("status") != "mühürlü" or set(res["match_ids"]) != set(map(str, match_ids)):
                raise LockboxReuseError(f"Geçersiz mühür: {reservation}")
        ov = self.overlaps(match_ids, exclude=reservation)
        if ov:
            kinds = ["mühürlü" if self.entries[k].get("status") == "mühürlü" else "açılmış" for k in ov]
            raise LockboxReuseError(
                f"Yeni set daha önce {'/'.join(sorted(set(kinds)))} setlerle ({', '.join(ov)}) maç paylaşıyor. "
                "Mühürlü setler yalnızca kendi ön kayıtlı değerlendirmeleri için açılabilir.")
        if reservation is not None:
            del self.entries[reservation]
        self.entries[lid] = {
            "status": "açıldı", "purpose": purpose,
            "opened_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "match_ids": sorted(map(str, match_ids)),
        }
        self._save()
        return lid


@dataclass
class Comparison:
    metric: str
    n: int
    mean_old: float
    mean_new: float
    diff: float
    ci_low: float
    ci_high: float
    margin: float
    verdict: str
    explanation: str

    def to_dict(self) -> dict:
        return {k: (round(v, 5) if isinstance(v, float) else v) for k, v in self.__dict__.items()}


def compare(loss_old: np.ndarray, loss_new: np.ndarray, margin: float, metric: str = "RPS",
            n_boot: int = 4000, alpha: float = 0.05, seed: int = 0, blocks: np.ndarray | None = None) -> Comparison:
    """Eşleştirilmiş bootstrap ile fark = yeni - eski (pozitif = yeni daha kötü).

    blocks: aynı haftanın maçları birbirine bağımlı olabileceğinden,
    verilirse yeniden örnekleme blok (ör. hafta) düzeyinde yapılır.
    """
    d = np.asarray(loss_new) - np.asarray(loss_old)
    rng = np.random.default_rng(seed)
    if blocks is None:
        idx = rng.integers(0, len(d), (n_boot, len(d)))
        boots = d[idx].mean(1)
    else:
        blocks = np.asarray(blocks)
        uniq = np.unique(blocks)
        sums = np.array([d[blocks == b].sum() for b in uniq])
        cnts = np.array([(blocks == b).sum() for b in uniq])
        pick = rng.integers(0, len(uniq), (n_boot, len(uniq)))
        boots = sums[pick].sum(1) / cnts[pick].sum(1)
    lo, hi = np.quantile(boots, [alpha, 1 - alpha])  # tek yönlü %95 sınırlar
    diff = float(d.mean())

    if hi < 0:
        verdict, why = "DAHA İYİ", "Fark aralığının tamamı sıfırın altında."
    elif hi < margin and lo > 0:
        verdict, why = "KÜÇÜK KÖTÜLEŞME (pay içinde)", (
            f"Yeni sürüm ölçülebilir biçimde kötü, ancak üst sınır ({hi:.5f}) tolerans payının ({margin}) altında.")
    elif hi < margin:
        verdict, why = "KÖTÜLEŞME YOK (pay içinde)", (
            f"Kötüleşmenin üst sınırı ({hi:.5f}) önceden belirlenen tolerans payının ({margin}) altında.")
    elif lo > margin:
        verdict, why = "KÖTÜLEŞME (pratikte önemli)", f"Alt sınır ({lo:.5f}) bile tolerans payını aşıyor."
    elif lo > 0:
        verdict, why = "KÖTÜLEŞME", "Fark aralığının tamamı sıfırın üstünde."
    else:
        verdict, why = "BELİRSİZ", (
            f"Kötüleşmenin üst sınırı ({hi:.5f}) tolerans payını ({margin}) aşıyor. Anlamlı kötüleşme "
            "bulunmaması kötüleşme olmadığını göstermez; daha fazla veri (yeni bir kilitli set) gerekir.")
    return Comparison(metric, len(d), float(np.mean(loss_old)), float(np.mean(loss_new)), diff,
                      float(lo), float(hi), margin, verdict, why)


def evaluate_on_lockbox(registry: LockboxRegistry, lockbox: pd.DataFrame, incumbent, challenger,
                        margin: float = 0.002, purpose: str | None = None, seed: int = 0) -> dict:
    """Kilitli seti tek seferlik açar, iki sürümü aynı maçlarda karşılaştırır."""
    lid = registry.open(lockbox["match_id"], purpose or f"{incumbent.name} vs {challenger.name}")
    y = outcome(lockbox["home_goals"], lockbox["away_goals"])
    p_old, p_new = incumbent.predict_proba(lockbox), challenger.predict_proba(lockbox)
    weeks = lockbox["kickoff"].dt.strftime("%G-%V").to_numpy()
    out = {"kilitli_set": lid, "maç_sayısı": int(len(lockbox))}
    out["rps"] = compare(rps(p_old, y), rps(p_new, y), margin, "RPS", seed=seed, blocks=weeks).to_dict()
    out["log_loss"] = compare(log_loss(p_old, y), log_loss(p_new, y), margin * 5, "log-loss", seed=seed, blocks=weeks).to_dict()
    return out
