"""Kilitli set B'nin TEK SEFERLİK açılışı (ön kayıt: preregistration_t1_B.md)."""
import json
import os
import subprocess

from data import load
from futbol_lab.evaluation import LockboxRegistry
from futbol_lab.versions import VERSIONS, evaluate_versions

HERE = os.path.dirname(os.path.abspath(__file__))
TRAIN = ["2017/2018", "2018/2019", "2019/2020", "2020/2021", "2021/2022", "2022/2023", "2023/2024", "2024/2025"]
RESERVATION = "mühür:f631739199d61c39"

df = load()
reg = LockboxRegistry(os.path.join(HERE, "lockbox_registry.json"))
box_ids = reg.entries[RESERVATION]["match_ids"]
prereg = subprocess.run(["git", "log", "-1", "--format=%H", "--", os.path.join(HERE, "preregistration_t1_B.md")],
                        capture_output=True, text=True).stdout.strip()
assert prereg, "Ön kayıt commit'lenmeden kilitli set açılamaz"
train_ids = df.loc[df["season"].isin(TRAIN), "match_id"].tolist()
res = evaluate_versions(reg, df, train_ids, box_ids, VERSIONS["v1"], VERSIONS["v4"], margin_rps=0.002, margin_ll=0.010,
                        purpose=f"T1 kilitli set B: v4 vs v1 (ön kayıt {prereg[:7]})", reservation=RESERVATION)
res.pop("_maç_bazında", None)
res["ön_kayıt_commit"] = prereg
res["eğitim_sezonları"], res["kilitli_sezon"] = TRAIN, "2025/2026"
json.dump(res, open(os.path.join(HERE, "results", "lockbox_t1_B.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
