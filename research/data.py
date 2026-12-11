"""Gerçek veri: football-data.co.uk Süper Lig (T1) dosyalarını indirir/önbellekler."""
from __future__ import annotations

import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from futbol_lab.sources import football_data as fd  # noqa: E402

CACHE = os.path.join(ROOT, "data", "raw")
URL = "https://www.football-data.co.uk/mmz4281/{code}/{div}.csv"


def fetch(div: str = "T1", first: int = 2017, last: int = 2026, refresh: bool = False) -> dict:
    os.makedirs(CACHE, exist_ok=True)
    files = {}
    for y in range(first, last + 1):
        code = fd.season_code(y)
        path = os.path.join(CACHE, f"{div}_{code}.csv")
        if refresh or not os.path.exists(path):
            with urllib.request.urlopen(URL.format(code=code, div=div), timeout=60) as r:
                open(path, "wb").write(r.read())
        files[f"{y}/{y + 1}"] = open(path, encoding="utf-8", errors="replace").read()
    return files


def load(div: str = "T1", first: int = 2017, last: int = 2026):
    return fd.load_many(fetch(div, first, last))
