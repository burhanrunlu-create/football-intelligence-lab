"""Kilitli set A'nın TEK SEFERLİK açılışı (ön kayıt: preregistration_t1_A.md).

Defter (lockbox_registry.json) depoya işlenir; ikinci çalıştırma LockboxReuseError ile durur.
"""
import json
import os
import subprocess

from data import load
from futbol_lab.evaluation import LockboxRegistry
from futbol_lab.versions import VERSIONS, evaluate_versions

HERE = os.path.dirname(os.path.abspath(__file__))
TRAIN = ["2017/2018", "2018/2019", "2019/2020", "2020/2021", "2021/2022", "2022/2023"]
LOCKBOX_A = ["2023/2024", "2024/2025"]

df = load()
ids = lambda seasons: df.loc[df["season"].isin(seasons), "match_id"].tolist()  # noqa: E731
reg = LockboxRegistry(os.path.join(HERE, "lockbox_registry.json"))
prereg = subprocess.run(["git", "log", "-1", "--format=%H", "--", os.path.join(HERE, "preregistration_t1_A.md")],
                        capture_output=True, text=True).stdout.strip()
res = evaluate_versions(reg, df, ids(TRAIN), ids(LOCKBOX_A), VERSIONS["v1"], VERSIONS["v3"],
                        margin_rps=0.002, margin_ll=0.010, purpose=f"T1 kilitli set A: v3 vs v1 (ön kayıt {prereg[:7]})")
res.pop("_maç_bazında", None)
res["ön_kayıt_commit"] = prereg
res["eğitim_sezonları"], res["kilitli_sezonlar"] = TRAIN, LOCKBOX_A
json.dump(res, open(os.path.join(HERE, "results", "lockbox_t1_A.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
