"""Beş lig kilitli set D'nin TEK SEFERLİK açılışı (ön kayıt: preregistration_multi_D.md)."""
import json
import os
import subprocess

from multi import load_multi
from futbol_lab.evaluation import LockboxRegistry
from futbol_lab.versions import VERSIONS, evaluate_versions

HERE = os.path.dirname(os.path.abspath(__file__))
RESERVATION = "mühür:2123a729d99a4f1e"
df = load_multi()
reg = LockboxRegistry(os.path.join(HERE, "lockbox_registry.json"))
box_ids = reg.entries[RESERVATION]["match_ids"]
prereg = subprocess.run(["git", "log", "-1", "--format=%H", "--", os.path.join(HERE, "preregistration_multi_D.md")],
                        capture_output=True, text=True).stdout.strip()
assert prereg, "Ön kayıt commit'lenmeden kilitli set açılamaz"
train_ids = df.loc[df["season"] < "2023/2024", "match_id"].tolist()
data = df[df["season"] <= "2024/2025"]  # mühürlü E ve F hesaplamaya hiç girmez
res = evaluate_versions(reg, data, train_ids, box_ids, VERSIONS["v1"], VERSIONS["v6"], margin_rps=0.002, margin_ll=0.010,
                        purpose=f"5 lig kilitli set D: v6 vs v1 (ön kayıt {prereg[:7]})", reservation=RESERVATION)
per = res.pop("_maç_bazında")
g = per.groupby("league")
res["lig_bazında_betimleyici"] = {lg: {"maç": int(len(x)), "v1_rps": round(float(x.rps_eski.mean()), 5),
                                       "v6_rps": round(float(x.rps_yeni.mean()), 5),
                                       "fark": round(float((x.rps_yeni - x.rps_eski).mean()), 5)} for lg, x in g}
res["ön_kayıt_commit"] = prereg
json.dump(res, open(os.path.join(HERE, "results", "lockbox_multi_D.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
