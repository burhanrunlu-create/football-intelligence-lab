"""Teknik direktör değişikliği verisi (Wikipedia, CC BY-SA 4.0) ve ek-bilgi sınaması (H27).

Veri: en.wikipedia.org sezon sayfalarındaki "Managerial changes" tabloları, resmî MediaWiki API ile
(futbol_lab.sources.wikipedia_results._get, açıklayıcı User-Agent, toplu ve az istek). Her satırdan takım ve
yeni teknik direktörün göreve başlama tarihi (satırdaki son tarih) alınır; sezonun ilk maçından önceki
(sezon öncesi) değişiklikler dışlanır. Takım adları football-data adlarına yakın-eşleştirme ile bağlanır;
eşleşmeyenler raporlanır, uydurulmaz.

Sınama (yalnızca geliştirme sezonları 2021/22–2024/25; mühürlü 2025/26+ kullanılmaz):
* Olay: takımın yeni teknik direktörle oynadığı ilk 1–5 maç ("yeni hoca" penceresi).
* Soru 1: bu maçlarda takımın gerçekleşen puanı, yürürlükteki modelin (v8/v1) beklediği puandan farklı mı?
* Soru 2: piyasanın beklediğinden farklı mı? (piyasa bu bilgiyi zaten fiyatlıyor mu)
* Soru 3: modelin olasılığına "yeni hoca" etkisi eklenince log-loss iyileşiyor mu? Katsayı bir sezon dışarıda
  bırakılarak (leave-one-season-out) tahmin edilir; fark için bootstrap güven aralığı.
"""
import difflib
import json
import os
import re
import sys
import unicodedata
from datetime import datetime

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, ROOT]

from futbol_lab.sources import wikipedia_results as wiki  # noqa: E402

LEAGUES = {"E0": "Premier League", "SP1": "La Liga", "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1", "T1": "Süper Lig"}
YEARS = range(2021, 2025)
WINDOW = 5
OUT = os.path.join(HERE, "results", "manager_changes.json")
DATE_RE = re.compile(r"\b(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December) (\d{4})\b")


def _norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(fc|cf|ac|as|ss|sc|afc|1\. ?fc|fk|sk|cd|rcd|ud|sd|ca|club|calcio|de|f\.c\.|a\.s\.)\b", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _clean(cell):
    cell = re.sub(r"<ref[^>]*/>", "", cell)
    cell = re.sub(r"<ref.*?</ref>", "", cell, flags=re.S)
    cell = re.sub(r"\{\{flagicon\|[^}]*\}\}", "", cell)
    return cell


def parse_changes(text):
    i = text.lower().find("managerial changes")
    if i < 0:
        return []
    j = text.find("|}", i)
    body = _clean(text[i:j])
    rows = []
    for r in body.split("\n|-")[1:]:
        lines = [x for x in r.split("\n") if x.startswith("|") and not x.startswith("|-") and not x.startswith("|}")]
        if not lines:
            continue
        first = lines[0].lstrip("|").split("||")[0]
        if re.match(r'^\s*[a-z]+\s*=', first) and "|" in first:  # hücre özniteliği (align=, rowspan=, style=)
            first = first.split("|", 1)[1]
        first = re.sub(r'\b(nowrap|align|rowspan|colspan|style)\b\s*(=\s*("[^"]*"|\S+))?', "", first)
        m = re.search(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", first)
        team = (m.group(2) or m.group(1)) if m else re.sub(r"[{}\[\]'|]", "", first).strip()
        dates = [datetime.strptime(" ".join(d), "%d %B %Y") for d in DATE_RE.findall(r)]
        if not dates or not team:
            continue
        caretaker = bool(re.search(r"caretaker|interim", r, re.I))
        rows.append({"takım": team, "tarih": max(dates).strftime("%Y-%m-%d"), "geçici": caretaker})
    return rows


def fetch_changes():
    titles = {(d, y): f"{y}–{str(y + 1)[-2:]} {n}" for d, n in LEAGUES.items() for y in YEARS}
    pages = {}
    tl = list(titles.values())
    for k in range(0, len(tl), 12):
        pages.update(wiki.wikitexts(tl[k:k + 12]))
    return {key: parse_changes(pages[t][0]) for key, t in titles.items() if t in pages}


def main():
    sys.path.insert(0, HERE)
    from data import CACHE, load
    from devdata import development
    from futbol_lab.schema import normalize
    T = pd.read_csv(os.path.join(CACHE, "weekly_table.csv"))  # research/weekly_table.py (yalnızca ≤ 2024/25)
    T = T[T["div"].isin(LEAGUES)].copy()
    names = pd.concat([normalize(development(load(d)))[["match_id", "home_team", "away_team"]] for d in LEAGUES])
    T = T.merge(names, on="match_id", how="inner")
    T["date"] = pd.to_datetime(T["tarih"])
    T["season"] = T["sezon"]
    T["result"] = np.where(T.hg > T.ag, "H", np.where(T.hg == T.ag, "D", "A"))
    T["p_home"], T["p_draw"], T["p_away"] = T.p1, T.px, T.p2
    inv = 1 / T[["oh", "od", "oa"]]
    inv = inv.div(inv.sum(axis=1), axis=0)
    T["q_home"], T["q_draw"], T["q_away"] = inv.oh, inv.od, inv.oa
    changes = fetch_changes()
    unmatched, events = [], []
    for (div, y), rows in changes.items():
        season = f"{y}/{y + 1}"
        S = T[(T["div"] == div) & (T["season"] == season)]
        if S.empty:
            continue
        teams = sorted(set(S.home_team) | set(S.away_team))
        nt = {_norm(t): t for t in teams}
        start = S.date.min()
        for r in rows:
            d = pd.Timestamp(r["tarih"])
            if d <= start:
                continue
            cand = difflib.get_close_matches(_norm(r["takım"]), list(nt), n=1, cutoff=0.6)
            if not cand:
                unmatched.append(f"{div} {season} {r['takım']}")
                continue
            events.append({"div": div, "season": season, "team": nt[cand[0]], "date": d, "geçici": r["geçici"]})
    E = pd.DataFrame(events).drop_duplicates(["div", "season", "team", "date"])
    # her takım-maç için: son değişiklikten beri kaçıncı maç (1..WINDOW) — yalnızca maçtan ÖNCE başlayan hocalar
    T = T.sort_values("date").reset_index(drop=True)
    for side in ("home", "away"):
        T[f"{side}_newmgr"] = 0
    for (div, season, team), g in E.groupby(["div", "season", "team"]):
        S = T[(T["div"] == div) & (T["season"] == season) & ((T.home_team == team) | (T.away_team == team))]
        dates = sorted(g.date)
        for d in dates:
            after = S[S.date > d].head(WINDOW)
            nxt = [x for x in dates if x > d]
            if nxt:
                after = after[after.date <= nxt[0]]
            for idx, row in after.iterrows():
                side = "home" if row.home_team == team else "away"
                T.loc[idx, f"{side}_newmgr"] = 1
    need = ["p_home", "p_draw", "p_away", "q_home", "q_draw", "q_away", "result"]
    miss = [c for c in need if c not in T.columns]
    if miss:
        raise SystemExit(f"tabloda eksik sütun: {miss}; sütunlar: {list(T.columns)}")
    T = T.dropna(subset=need)
    y = T.result.map({"H": 0, "D": 1, "A": 2}).to_numpy()
    P = T[["p_home", "p_draw", "p_away"]].to_numpy()
    Q = T[["q_home", "q_draw", "q_away"]].to_numpy()
    x = (T.home_newmgr - T.away_newmgr).to_numpy().astype(float)  # +1: yalnız ev sahibinde yeni hoca

    def adj(P, b):  # ev–deplasman log-olasılık oranını b·x kaydır, beraberlik oranı korunur
        L = np.log(np.clip(P, 1e-9, 1))
        L[:, 0] += b * x / 2
        L[:, 2] -= b * x / 2
        E_ = np.exp(L)
        return E_ / E_.sum(1, keepdims=True)

    def ll(P, idx):
        return -np.log(np.clip(P[idx, y[idx]], 1e-12, 1))

    seasons = T.season.to_numpy()
    out_b, base, new = {}, np.zeros(len(T)), np.zeros(len(T))
    grid = np.linspace(-0.6, 0.6, 61)
    for s in sorted(set(seasons)):
        tr, te = np.where(seasons != s)[0], np.where(seasons == s)[0]
        b = grid[np.argmin([ll(adj(P, g), tr).mean() for g in grid])]
        out_b[s] = round(float(b), 3)
        base[te] = ll(P, te)
        new[te] = ll(adj(P, b), te)
    d = new - base
    rng = np.random.default_rng(7)
    bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(2000)]
    ev = x != 0
    sgn = x[ev]
    pts = lambda pr, yy: np.where(sgn > 0, 3 * pr[:, 0] + pr[:, 1], 3 * pr[:, 2] + pr[:, 1])  # noqa: E731
    act = np.where(sgn > 0, np.select([y[ev] == 0, y[ev] == 1], [3, 1], 0), np.select([y[ev] == 2, y[ev] == 1], [3, 1], 0))
    res = {
        "kaynak": "Wikipedia sezon sayfaları 'Managerial changes' (CC BY-SA 4.0), resmî MediaWiki API",
        "ligler": list(LEAGUES), "sezonlar": [f"{y}/{y + 1}" for y in YEARS], "pencere_maç": WINDOW,
        "sezon_içi_değişiklik": int(len(E)), "geçici_hoca_oranı": round(float(E["geçici"].mean()), 3) if len(E) else None,
        "eşleşmeyen_takım_adları": unmatched,
        "yeni_hoca_maçı": int(ev.sum()), "toplam_maç": int(len(T)),
        "puan_maç_başı": {"gerçekleşen": round(float(act.mean()), 3), "model_beklentisi": round(float(pts(P[ev], y[ev]).mean()), 3),
                           "piyasa_beklentisi": round(float(pts(Q[ev], y[ev]).mean()), 3)},
        "model_ek_bilgi": {"katsayı_b_(sezon_dışarıda)": out_b, "log_loss_farkı_tüm_maçlar": round(float(d.mean()), 6),
                            "yüzde95": [round(float(np.percentile(bs, 2.5)), 6), round(float(np.percentile(bs, 97.5)), 6)],
                            "log_loss_farkı_yeni_hoca_maçlarında": round(float(d[ev].mean()), 5)},
    }
    lo, hi = res["model_ek_bilgi"]["yüzde95"]
    res["karar"] = ("DOĞRULANDI (geliştirmede): ek bilgi var" if hi < 0 and d.mean() <= -0.0005 else
                    "REDDEDİLDİ: ek bilgi yok ya da kötüleştiriyor" if lo >= 0 else
                    "PRATİK FAYDA YOK: güven aralığının tamamı ±0,0005 log-loss içinde (eşdeğerlik sınırı)" if -0.0005 < lo and hi < 0.0005 else
                    "BELİRSİZ: güven aralığı 0'ı içeriyor; kötüleşme olmadığı da kanıtlanmadı")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
