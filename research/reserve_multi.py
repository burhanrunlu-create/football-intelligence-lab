"""Beş lig için kilitli setleri mühürler (bir kez çalıştırılır)."""
import os

from multi import load_multi
from futbol_lab.evaluation import LockboxRegistry

HERE = os.path.dirname(os.path.abspath(__file__))
df = load_multi()
pl = df[df["match_status"] == "oynandı"]
reg = LockboxRegistry(os.path.join(HERE, "lockbox_registry.json"))
d = reg.reserve(pl.loc[pl["season"].isin(["2023/2024", "2024/2025"]), "match_id"], "5 lig kilitli set D (2023/24+2024/25)")
e = reg.reserve(pl.loc[pl["season"] == "2025/2026", "match_id"], "5 lig kilitli set E (2025/26)")
last = pl.loc[pl["season"] == "2026/2027", "kickoff"].max()[:10]
f = reg.reserve(pl.loc[pl["season"] == "2026/2027", "match_id"], f"5 lig kilitli set F (2026/27, {last} tarihine kadar)")
print(d, e, f)
