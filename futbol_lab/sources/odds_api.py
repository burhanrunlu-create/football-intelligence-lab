"""The Odds API oranları (Cloudflare işçisi önbelleği /odds üzerinden; anahtar yalnızca işçide durur).

İşçi, ücretsiz paketin aylık 500 kredisini aşmayacak biçimde, maçı yaklaşan liglerin bahis şirketleri ortalamasını
(1X2 ve 2,5 alt/üst) günde en fazla bir kez alır. Bu modül o önbelleği football-data.co.uk fikstür biçimine çevirir:
Div, HomeTeam, AwayTeam, AvgH, AvgD, AvgA, Avg>2.5, Avg<2.5 ve her satırın gerçek alınma zamanı (_OddsTime).
Takım adları ligin bilinen adlarıyla eşlenir; eşlenemeyen maç atlanır (yanlış eşleme yerine eksik kalır).
"""
import pandas as pd

from ..results_feed import team_map
from . import football_data_org as fo

SOURCE = "The Odds API, bahis şirketleri ortalaması (bölge: eu)"
COLS = ["Div", "HomeTeam", "AwayTeam", "AvgH", "AvgD", "AvgA", "Avg>2.5", "Avg<2.5", "_OddsTime", "_OddsSource"]


def fetch() -> dict:
    return fo.get_json("/odds")


def rows_for_div(odds: dict, div: str, ref_names: list) -> tuple[pd.DataFrame, dict]:
    ms = [m for lg in (odds or {}).get("ligler", {}).values() if lg.get("div") == div for m in lg.get("maçlar", [])
          for _ in [m.setdefault("_alındı", lg.get("alındı"))]]
    if not ms:
        return pd.DataFrame(columns=COLS), {"maç": 0}
    ref = sorted({n for n in ref_names if isinstance(n, str)})
    nm = team_map(ref, sorted({m[k] for m in ms for k in ("ev", "deplasman")}))
    rows, unmapped = [], set()
    for m in ms:
        h, a = nm.get(m["ev"]), nm.get(m["deplasman"])
        if not h or not a:
            unmapped |= {x for x, y in ((m["ev"], h), (m["deplasman"], a)) if not y}
            continue
        rows.append({"Div": div, "HomeTeam": h, "AwayTeam": a, **{c: m.get(c) for c in COLS[3:8]},
                     "_OddsTime": m.get("_alındı"), "_OddsSource": SOURCE})
    return pd.DataFrame(rows, columns=COLS), {"maç": len(ms), "eşlenen": len(rows), "eşlenemeyen_takımlar": sorted(unmapped)}


def merge(fx: pd.DataFrame, api: pd.DataFrame) -> pd.DataFrame:
    """co.uk satırlarının oranlarını, aynı maç için daha yeni olan The Odds API oranlarıyla değiştirir; olmayan maçları ekler."""
    if api is None or not len(api):
        return fx
    fx = fx.copy()
    for c in COLS:
        if c not in fx.columns:
            fx[c] = pd.NA
    key = lambda d: d["Div"].astype(str) + "|" + d["HomeTeam"].astype(str) + "|" + d["AwayTeam"].astype(str)  # noqa: E731
    k_api = set(key(api))
    fx = fx[~key(fx).isin(k_api)]
    return pd.concat([fx, api], ignore_index=True)


def add_fixtures(sub: str, odds: dict, div: str, hist: list, start: pd.Timestamp, end: pd.Timestamp) -> tuple[str, dict]:
    """Fikstür metnine (co.uk biçimi) The Odds API'de olup henüz olmayan başlamamış maçları ekler."""
    from . import football_data as fd
    base = fd.convert_auto(hist) if hist else None
    ref = sorted(set(base.home_team) | set(base.away_team)) if base is not None and len(base) else []
    ms = [m for lg in (odds or {}).get("ligler", {}).values() if lg.get("div") == div for m in lg.get("maçlar", [])
          if start <= pd.Timestamp(m["başlama"]) <= end and pd.Timestamp(m["başlama"]) > pd.Timestamp.now(tz="UTC")]
    if not ms or not ref:
        return sub, {"eklenen": 0}
    nm = team_map(ref, sorted({m[k] for m in ms for k in ("ev", "deplasman")}))
    cur = fo.read_csv_text(sub)
    have = set(zip(cur.get("HomeTeam", []), cur.get("AwayTeam", [])))
    rows, unmapped = [], set()
    for m in ms:
        h, a = nm.get(m["ev"]), nm.get(m["deplasman"])
        if not h or not a:
            unmapped |= {x for x, y in ((m["ev"], h), (m["deplasman"], a)) if not y}
            continue
        if (h, a) in have:
            continue
        d, t = fo._uk_date_time(m["başlama"])
        rows.append({"Div": div, "Date": d, "Time": t, "HomeTeam": h, "AwayTeam": a})
        have.add((h, a))
    if rows:
        add = pd.DataFrame(rows, columns=fo.CO_UK_COLS)
        sub = fo.to_csv_text(fo.CO_UK_COLS, add) if not len(cur) else sub.rstrip("\n") + "\n" + fo.to_csv_text(list(cur.columns), add).split("\n", 1)[1]
    return sub, {"eklenen": len(rows), "eşlenemeyen_takımlar": sorted(unmapped)}
