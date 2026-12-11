"""Beş büyük lig (E0, SP1, I1, D1, F1) için ortak yükleyici."""
import pandas as pd

from data import fetch
from futbol_lab.sources import football_data as fd

DIVS = ["E0", "SP1", "I1", "D1", "F1"]


def load_multi(first: int = 2017, last: int = 2026) -> pd.DataFrame:
    return pd.concat([fd.load_many(fetch(div, first, last)) for div in DIVS], ignore_index=True)
