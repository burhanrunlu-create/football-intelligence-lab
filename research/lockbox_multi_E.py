"""Beş lig kilitli set E'nin TEK SEFERLİK açılışı (ön kayıt: preregistration_multi_E.md)."""
import json
import os
import subprocess

from multi import load_multi
from futbol_lab.evaluation import LockboxRegistry
from futbol_lab.versions import VERSIONS, evaluate_versions

HERE = os.path.dirname(os.path.abspath(__file__))
RESERVATION = "mühür:1fe709e5cc8d1d10"
PREREG = os.path.join(HERE, "preregistration_multi_E.md")
prereg = subprocess.run(["git", "log", "-1", "--format=%H", "--", PREREG], capture_output=True, text=True).stdout.strip()
assert prereg, "Ön kayıt commit'lenmeden kilitli set açılamaz"
pushed = subprocess.run(["git", "branch", "-r", "--contains", prereg], capture_output=True, text=True).stdout.strip()
assert pushed, "Ön kayıt GitHub'a gönderilmeden kilitli set açılamaz"
df = load_multi()
reg = LockboxRegistry(os.path.join(HERE, "lockbox_registry.json"))
box_ids = reg.entries[RESERVATION]["match_ids"]
train_ids = df.loc[df["season"] < "2025/2026", "match_id"].tolist()
data = df[df["season"] <= "2025/2026"]  # mühürlü F hesaplamaya hiç girmez
res = evaluate_versions(reg, data, train_ids, box_ids, VERSIONS["v6"], VERSIONS["v8"], margin_rps=0.002, margin_ll=0.010,
                        purpose=f"5 lig kilitli set E: v8 vs v6 (ön kayıt {prereg[:7]})", reservation=RESERVATION)
per = res.pop("_maç_bazında")
res["lig_bazında_betimleyici"] = {lg: {"maç": int(len(x)), "v6_rps": round(float(x.rps_eski.mean()), 5),
                                       "v8_rps": round(float(x.rps_yeni.mean()), 5),
                                       "fark": round(float((x.rps_yeni - x.rps_eski).mean()), 5)} for lg, x in per.groupby("league")}
res["ön_kayıt_commit"] = prereg
json.dump(res, open(os.path.join(HERE, "results", "lockbox_multi_E.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
