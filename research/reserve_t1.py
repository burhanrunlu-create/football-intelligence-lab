"""Gelecekteki sürümler için kilitli setleri mühürler (bir kez çalıştırılır)."""
import os

from data import load
from futbol_lab.evaluation import LockboxRegistry

HERE = os.path.dirname(os.path.abspath(__file__))
df = load()
played = df[df["match_status"] == "oynandı"]
reg = LockboxRegistry(os.path.join(HERE, "lockbox_registry.json"))
b = reg.reserve(played.loc[played["season"] == "2025/2026", "match_id"], "T1 kilitli set B (2025/26): sonraki sürüm için, ön kayıt gerekir")
c = reg.reserve(played.loc[played["season"] == "2026/2027", "match_id"],
                f"T1 kilitli set C (2026/27, {played.loc[played['season'] == '2026/2027', 'kickoff'].max()[:10]} tarihine kadar oynanan maçlar)")
print(b, c)
