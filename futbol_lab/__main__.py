"""Komut satırı: python -m futbol_lab {demo|check|experiment} [csv] [--as-of ...] [--registry ...]"""
from __future__ import annotations

import argparse
import json
import os

from . import web_api


def main(argv=None):
    ap = argparse.ArgumentParser(prog="futbol_lab")
    ap.add_argument("komut", choices=["demo", "check", "experiment"])
    ap.add_argument("csv", nargs="?")
    ap.add_argument("--as-of", default="")
    ap.add_argument("--min-score", type=float, default=50.0)
    ap.add_argument("--registry", default="lockbox_registry.json", help="kilitli set defteri dosyası")
    a = ap.parse_args(argv)
    if a.komut == "demo":
        print(web_api.demo_csv(), end="")
        return
    text = open(a.csv, encoding="utf-8").read()
    if a.komut == "check":
        print(json.dumps(json.loads(web_api.run_check(text, a.as_of, a.min_score)), ensure_ascii=False, indent=2))
    else:
        reg = open(a.registry, encoding="utf-8").read() if os.path.exists(a.registry) else "{}"
        res = json.loads(web_api.run_experiments(text, reg))
        with open(a.registry, "w", encoding="utf-8") as fh:
            json.dump(res.pop("defter"), fh, ensure_ascii=False, indent=2)
        print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
