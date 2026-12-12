"""StatsBomb açık olay verisi (https://github.com/statsbomb/open-data) — 2015/16 beş büyük lig.

Lisans: StatsBomb Open Data, ticari olmayan araştırma için atıfla serbest. Ham dosyalar depoya
konmaz; bu betik indirir, maç başına küçük özet tablolar çıkarır (data/raw/statsbomb/, git dışı)
ve ham olay dosyasını saklamaz.

Bu sezon (2015/16), football-data tabanlı kilitli setlerin hiçbiriyle örtüşmez; tamamı
geliştirme/araştırma verisidir.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import os
import sys
import urllib.request

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "data", "raw", "statsbomb")
BASE = "https://raw.githubusercontent.com/statsbomb/open-data/master/data/"
COMPS = {2: "Premier League", 11: "La Liga", 12: "Serie A", 9: "Bundesliga", 7: "Ligue 1"}
SEASON_ID = 27  # 2015/2016


def _get(path: str):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(BASE + path, timeout=120) as r:
                return json.loads(r.read())
        except Exception:  # noqa: BLE001
            if attempt == 3:
                raise


def _minute(e) -> float:
    return e["minute"] + e["second"] / 60


def extract(match: dict, league: str) -> dict:
    mid = match["match_id"]
    ev = _get(f"events/{mid}.json")
    home, away = match["home_team"]["home_team_name"], match["away_team"]["away_team_name"]
    shots, cards, subs, goals, keyp, press = [], [], [], [], [], {}
    style = {home: {}, away: {}}
    xi, players = {}, []
    for e in ev:
        t = e["type"]["name"]
        team = e.get("team", {}).get("name")
        if e.get("period", 1) > 4:
            continue
        pid = e.get("player", {}).get("id")
        if t == "Starting XI":
            xi[team] = sorted(p["player"]["id"] for p in e["tactics"]["lineup"])
            players += [(mid, team, p["player"]["id"], p["player"]["name"], p["position"]["name"]) for p in e["tactics"]["lineup"]]
        elif t == "Shot":
            s = e["shot"]
            goal = s["outcome"]["name"] == "Goal"
            shots.append((mid, team, e["period"], _minute(e), s.get("statsbomb_xg", 0.0), int(goal), s["type"]["name"], pid, e["id"]))
            if goal:
                goals.append((mid, team, e["period"], _minute(e), "şut"))
        elif t == "Own Goal For":
            goals.append((mid, team, e["period"], _minute(e), "kendi kalesine"))
        elif t in ("Foul Committed", "Bad Behaviour"):
            card = (e.get("foul_committed") or e.get("bad_behaviour") or {}).get("card", {}).get("name")
            if card:
                cards.append((mid, team, e["period"], _minute(e), card, pid))
        elif t == "Substitution":
            subs.append((mid, team, e["period"], _minute(e), pid, e["substitution"]["replacement"]["id"]))
        elif t == "Pass" and e["pass"].get("assisted_shot_id"):
            keyp.append((mid, team, pid, e["pass"]["assisted_shot_id"]))
        if t == "Pressure" and team:
            k = (team, int(_minute(e)))
            press[k] = press.get(k, 0) + 1
        if team in style:
            st = style[team]
            if t == "Pass":
                st["pas"] = st.get("pas", 0) + 1
                ln = e["pass"].get("length", 0)
                st["pas_uzunluk"] = st.get("pas_uzunluk", 0) + ln
                st["uzun_pas"] = st.get("uzun_pas", 0) + (ln >= 32)
            elif t == "Pressure":
                st["pres"] = st.get("pres", 0) + 1
                x = e.get("location", [0])[0]
                st["ileri_pres"] = st.get("ileri_pres", 0) + (x >= 80)
            elif t == "Dribble":
                st["çalım"] = st.get("çalım", 0) + 1
            elif t == "Ball Recovery":
                st["top_kazanma"] = st.get("top_kazanma", 0) + 1
    end = max((_minute(e) for e in ev if e.get("period") == 2), default=90.0)
    return {
        "match": (mid, league, match["match_date"], match.get("kick_off"), home, away,
                  match["home_score"], match["away_score"], match.get("match_week"), end,
                  match.get("season", {}).get("season_name"), match.get("competition_stage", {}).get("name")),
        "shots": shots, "goals": goals, "cards": cards, "subs": subs, "keypass": keyp,
        "press": [(mid, tm, mn, c) for (tm, mn), c in press.items()],
        "players": players,
        "xi": [(mid, tm, json.dumps(v)) for tm, v in xi.items()],
        "style": [(mid, tm, json.dumps(v)) for tm, v in style.items()],
    }


TABLES = {
    "match": ["match_id", "league", "date", "kick_off", "home", "away", "home_score", "away_score", "week", "end_minute", "season", "stage"],
    "shots": ["match_id", "team", "period", "minute", "xg", "goal", "shot_type", "player", "shot_id"],
    "goals": ["match_id", "team", "period", "minute", "kind"],
    "cards": ["match_id", "team", "period", "minute", "card", "player"],
    "subs": ["match_id", "team", "period", "minute", "player_off", "player_on"],
    "keypass": ["match_id", "team", "player", "shot_id"],
    "press": ["match_id", "team", "minute", "count"],
    "players": ["match_id", "team", "player", "name", "position"],
    "xi": ["match_id", "team", "players"],
    "style": ["match_id", "team", "stats"],
}


def jobs_for(set_name: str) -> list:
    if set_name == "2015":
        return [(cid, SEASON_ID, name) for cid, name in COMPS.items()]
    out = []
    for c in _get("competitions.json"):
        start = int(str(c["season_name"])[:4])
        if c["competition_gender"] == "male" and start >= 2018 and not c.get("competition_youth"):
            out.append((c["competition_id"], c["season_id"], f'{c["competition_name"]} {c["season_name"]}'))
    return out


def main(set_name: str = "2015", workers: int = 10):
    out_dir = OUT if set_name == "2015" else OUT + "_" + set_name
    os.makedirs(out_dir, exist_ok=True)
    jobs = []
    for cid, sid, league in jobs_for(set_name):
        for m in _get(f"matches/{cid}/{sid}.json"):
            jobs.append((m, league))
    print(f"{len(jobs)} maç", flush=True)
    acc = {k: [] for k in TABLES}
    with cf.ThreadPoolExecutor(workers) as ex:
        for n, res in enumerate(ex.map(lambda j: extract(*j), jobs), 1):
            acc["match"].append(res["match"])
            for k in TABLES:
                if k != "match":
                    acc[k].extend(res[k])
            if n % 200 == 0:
                print(n, flush=True)
    for k, rows in acc.items():
        pd.DataFrame(rows, columns=TABLES[k]).to_csv(os.path.join(out_dir, f"{k}.csv.gz"), index=False)
    print("tamam", flush=True)


# Olay dosyalarında bazı takımlar maç listesindekinden farklı adla geçer.
NAME_FIX = {"Marseille": "Olympique de Marseille", "Caen": "Stade Malherbe Caen"}


def load(set_name: str = "2015") -> dict:
    d = OUT if set_name == "2015" else OUT + "_" + set_name
    out = {k: pd.read_csv(os.path.join(d, f"{k}.csv.gz")) for k in TABLES if os.path.exists(os.path.join(d, f"{k}.csv.gz"))}
    for k, df in out.items():
        for c in ("team", "home", "away"):
            if c in df.columns:
                df[c] = df[c].replace(NAME_FIX)
    return out


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2015")
