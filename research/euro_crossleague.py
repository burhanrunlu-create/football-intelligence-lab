"""Avrupa kupaları ve ligler arası güç karşılaştırması (araştırma; aktif tahmin üretmez).

Veri
- Avrupa kupaları: openfootball/champions-league (kamu malı, CC0): Şampiyonlar Ligi 2016/17–2025/26,
  Avrupa Ligi ve Konferans Ligi 2020/21–2024/25 (90 dakika skoru; uzatma/penaltı sonuçları dışarıda).
- Ulusal ligler: football-data.co.uk 11 üst lig (E0 SP1 D1 I1 F1 N1 P1 B1 SC0 T1 G1). Mühürlü 2026/27 sezonu
  `devdata.development` ile tamamen dışarıda; her Avrupa maçında yalnızca o tarihten ÖNCE oynanmış lig maçları kullanılır.

Modeller (hepsi tarih sırasıyla, ileriye dönük; sonuç öğrenildikten sonra güncellenir)
- M0 taban: eğitim sezonlarının ev/beraberlik/deplasman oranları.
- M1 ülke gücü: R = L[ülke]; L Avrupa sonuçlarından Elo gibi güncellenir.
- M2 lig içi güç + ülke gücü: R = s·(takımın lig içi Elo'su − lig ortalaması) + L[ülke]. Lig verisi olmayan ülkelerde ilk terim 0.
- M3 M2 + takımın Avrupa'ya özgü düzeltmesi E[takım] (Avrupa sonuçlarıyla güncellenir).
Olasılık: d = R_ev − R_dep + ev avantajı (final tarafsız); P(ev)=σ10((d−θ)), P(dep)=σ10((−d−θ)), beraberlik = kalan.

Bölme (ön kayıt: research/preregistration_euro.md)
- Isınma: 2016/17–2017/18 (puanlanmaz). Ayar (geliştirme): 2018/19–2022/23.
- Bağımsız test: 2023/24–2025/26; ayarlar donduktan sonra BİR kez açılır.
Piyasa oranı yok: piyasa karşılaştırması yapılamaz.
"""
from __future__ import annotations

import difflib
import glob
import itertools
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
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from futbol_lab.sources import football_data as fd  # noqa: E402
from futbol_lab.schema import normalize  # noqa: E402
import devdata  # noqa: E402

CUP_DIR = os.environ.get("CUP_DIR", os.path.join(ROOT, "data", "raw", "euro"))
RAW = os.path.join(ROOT, "data", "raw")
COUNTRY_DIV = {"ENG": "E0", "ESP": "SP1", "GER": "D1", "ITA": "I1", "FRA": "F1", "NED": "N1", "POR": "P1",
               "BEL": "B1", "SCO": "SC0", "TUR": "T1", "GRE": "G1"}
COMP = {"cl": "Şampiyonlar Ligi", "el": "Avrupa Ligi", "conf": "Konferans Ligi"}
DEV = ["2018-19", "2019-20", "2020-21", "2021-22", "2022-23"]
TEST = ["2023-24", "2024-25", "2025-26"]
ALIAS = {  # openfootball adı (sadeleştirilmiş) -> football-data.co.uk adı
    "manchester city": "Man City", "manchester united": "Man United", "internazionale milano": "Inter", "sport lisboa e benfica": "Benfica",
    "sporting clube de portugal": "Sp Lisbon", "sporting": "Sp Lisbon", "psv": "PSV Eindhoven", "paris saint germain": "Paris SG",
    "atletico de madrid": "Ath Madrid", "athletic": "Ath Bilbao", "real betis balompie": "Betis", "real betis": "Betis",
    "borussia monchengladbach": "M'gladbach", "eintracht frankfurt": "Ein Frankfurt", "bayer 04 leverkusen": "Leverkusen",
    "olympiacos piraeus": "Olympiakos", "olympiacos": "Olympiakos", "istanbul basaksehir": "Buyuksehyr", "sporting braga": "Sp Braga",
    "vitoria sc": "Guimaraes", "vitoria guimaraes": "Guimaraes", "royal antwerp": "Antwerp", "union saint gilloise": "St. Gilloise",
    "royale union saint gilloise": "St. Gilloise", "heart of midlothian": "Hearts", "aek athens": "AEK", "aek": "AEK",
    "tottenham hotspur": "Tottenham", "wolverhampton wanderers": "Wolves", "west ham united": "West Ham", "newcastle united": "Newcastle",
    "nottingham forest": "Nott'm Forest", "leicester city": "Leicester", "brighton hove albion": "Brighton",
    "olympique lyonnais": "Lyon", "olympique de marseille": "Marseille", "olympique marseille": "Marseille", "losc lille": "Lille", "lille": "Lille",
    "stade rennais": "Rennes", "ogc nice": "Nice", "rc lens": "Lens", "stade brestois 29": "Brest", "as monaco": "Monaco", "monaco": "Monaco",
    "ssc napoli": "Napoli", "as roma": "Roma", "ss lazio": "Lazio", "juventus": "Juventus", "milan": "Milan", "atalanta": "Atalanta",
    "acf fiorentina": "Fiorentina", "bologna 1909": "Bologna", "torino": "Torino", "hellas verona": "Verona",
    "rb leipzig": "RB Leipzig", "borussia dortmund": "Dortmund", "bayern munchen": "Bayern Munich", "vfl wolfsburg": "Wolfsburg",
    "tsg 1899 hoffenheim": "Hoffenheim", "1 fc union berlin": "Union Berlin", "sport club freiburg": "Freiburg", "sc freiburg": "Freiburg",
    "vfb stuttgart": "Stuttgart", "1 fc koln": "FC Koln", "schalke 04": "Schalke 04", "hertha bsc": "Hertha", "1 fsv mainz 05": "Mainz",
    "real sociedad": "Sociedad", "villarreal": "Villarreal", "sevilla": "Sevilla", "valencia": "Valencia", "celta de vigo": "Celta",
    "real club celta de vigo": "Celta", "rcd espanyol de barcelona": "Espanol", "getafe": "Getafe", "granada": "Granada", "girona": "Girona",
    "az alkmaar": "AZ Alkmaar", "az": "AZ Alkmaar", "ajax": "Ajax", "feyenoord rotterdam": "Feyenoord", "fc twente": "Twente",
    "fc utrecht": "Utrecht", "vitesse": "Vitesse", "go ahead eagles": "Go Ahead Eagles",
    "rsc anderlecht": "Anderlecht", "club brugge": "Club Brugge", "kaa gent": "Gent", "krc genk": "Genk", "standard liege": "Standard",
    "fenerbahce": "Fenerbahce", "besiktas": "Besiktas", "galatasaray": "Galatasaray", "trabzonspor": "Trabzonspor", "sivasspor": "Sivasspor",
    "paok": "PAOK", "paok thessaloniki": "PAOK", "panathinaikos": "Panathinaikos", "aris thessaloniki": "Aris",
    "celtic": "Celtic", "rangers": "Rangers", "aberdeen": "Aberdeen", "hibernian": "Hibernian", "motherwell": "Motherwell",
    "aek athen": "AEK", "bor monchengladbach": "M'gladbach", "lazio roma": "Lazio", "lille osc": "Lille", "olympiakos piraeus": "Olympiakos",
    "pae olympiakos sfp": "Olympiakos", "paok saloniki": "PAOK", "racing club lens": "Lens", "racing lens": "Lens", "real sociedad futbol": "Sociedad",
    "sporting cp": "Sp Lisbon", "sporting clube braga": "Sp Braga",
    "fc porto": "Porto", "porto": "Porto", "gil vicente": "Gil Vicente", "rio ave": "Rio Ave", "santa clara": "Santa Clara",
}
STOP = {"fc", "cf", "ac", "afc", "sc", "sv", "club", "cd", "ud", "sl", "calcio", "kv", "fk", "sk", "as", "ss", "ssc", "rcd", "bc", "1909", "1907", "1899",
        "de", "the", "cfc", "ca", "rc", "sad", "jk", "nk", "bk", "if", "ik", "ff", "hsc", "ogc", "kaa", "krc", "rsc", "royal", "royale"}


def plain(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s.replace("&", " ")).strip()


def short(s: str) -> str:
    return " ".join(w for w in plain(s).split() if w not in STOP)


# ---------------- Avrupa kupaları ayrıştırma ----------------
LINE = re.compile(r"^\s*(?:(\d{1,2}[.:]\d{2})\s+)?(.+?)\s+\(([A-Z]{3})\)\s+v\s+(.+?)\s+\(([A-Z]{3})\)\s+(.*)$")
DATE = re.compile(r"^\s*(?:[A-Z][a-z]{2}\s+)?([A-Z][a-z]{2})\s+(\d{1,2})(?:\s+(\d{4}))?\s*$")
MON = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def parse_cup(path: str) -> list:
    season, comp = os.path.basename(path).replace(".txt", "").split("_", 1)
    y0 = int(season[:4])
    out, stage, cur = [], "", None
    for ln in open(path, encoding="utf-8"):
        ln = ln.rstrip("\n")
        if ln.startswith("▪"):
            stage = ln[1:].strip(); continue
        m = DATE.match(ln)
        if m and m.group(1) in MON:
            mon, d = MON[m.group(1)], int(m.group(2))
            yr = int(m.group(3)) if m.group(3) else (y0 if mon >= 7 else y0 + 1)
            cur = datetime(yr, mon, d); continue
        m = LINE.match(ln)
        if not m or cur is None:
            continue
        rest = m.group(6)
        if re.search(r"a\.?e\.?t|pen", rest, re.I):  # uzatma: 90 dk skoru parantezdeki ilk skor
            sc = re.search(r"\((\d+)-(\d+)", rest)
        else:
            sc = re.match(r"\s*(\d+)-(\d+)", rest)
        if not sc:
            continue
        out.append({"season": season, "comp": comp, "date": cur, "stage": stage, "home": m.group(2).strip(), "hc": m.group(3),
                    "away": m.group(4).strip(), "ac": m.group(5), "hg": int(sc.group(1)), "ag": int(sc.group(2)),
                    "neutral": stage.lower().startswith("final") and "-" not in stage})
    return out


def load_cups() -> pd.DataFrame:
    rows = []
    for p in sorted(glob.glob(os.path.join(CUP_DIR, "[0-9]*_*.txt"))):
        if "_quali" in p:
            continue
        rows += parse_cup(p)
    return pd.DataFrame(rows).sort_values("date", kind="stable").reset_index(drop=True)


# ---------------- Ulusal ligler: lig içi Elo ----------------
def load_domestic() -> pd.DataFrame:
    frames = []
    for div in COUNTRY_DIV.values():
        texts = [open(p, encoding="utf-8", errors="replace").read() for p in sorted(glob.glob(os.path.join(RAW, f"{div}_*.csv")))]
        df = normalize(fd.convert_auto(texts))
        df["div"] = div
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    df = df[df["home_goals"].notna()]
    df = devdata.development(df)  # mühürlü 2026/27 ve sonrası tamamen dışarıda
    df["date"] = pd.to_datetime(df["kickoff"], utc=True).dt.tz_localize(None)
    return df.sort_values("date", kind="stable").reset_index(drop=True)


def domestic_elo(dom: pd.DataFrame, K=20.0, H=55.0, regress=1 / 3, newcomer=-60.0):
    """Her lig için ayrı Elo. Döner: {(div, takım): [(tarih, lig ortalamasına göre puan), ...]} (her maçtan sonra)."""
    hist = {}
    for div, g in dom.groupby("div", sort=False):
        R, season_of = {}, None
        cur_teams = set()
        for r in g.itertuples():
            se = r.season if hasattr(r, "season") else (r.date.year if r.date.month >= 7 else r.date.year - 1)
            if se != season_of:
                if R:
                    mu = np.mean(list(R.values()))
                    for t in R:
                        R[t] = mu + (R[t] - mu) * (1 - regress)
                season_of, cur_teams = se, set()
            for t in (r.home_team, r.away_team):
                if t not in R:
                    R[t] = (np.mean(list(R.values())) if R else 1500.0) + (newcomer if R else 0.0)
                cur_teams.add(t)
            e = 1 / (1 + 10 ** (-(R[r.home_team] + H - R[r.away_team]) / 400))
            s = 1.0 if r.home_goals > r.away_goals else 0.5 if r.home_goals == r.away_goals else 0.0
            gd = abs(r.home_goals - r.away_goals)
            k = K * (1 + 0.5 * max(0, gd - 1)) ** 0.5
            R[r.home_team] += k * (s - e); R[r.away_team] -= k * (s - e)
            mu = np.mean([R[t] for t in cur_teams])
            for t in (r.home_team, r.away_team):
                hist.setdefault((div, t), []).append((r.date, R[t] - mu))
    return hist


def rating_before(hist, key, when):
    h = hist.get(key)
    if not h:
        return None
    lo, hi = 0, len(h)
    while lo < hi:
        mid = (lo + hi) // 2
        if h[mid][0] < when:
            lo = mid + 1
        else:
            hi = mid
    if lo == 0:
        return None
    d, v = h[lo - 1]
    return v if (when - d).days <= 200 else None  # yaz arası dahil; daha eskiyse (ör. küme düşmüş) bilinmiyor say


def build_names(cups: pd.DataFrame, dom: pd.DataFrame) -> dict:
    by_div = {div: sorted(set(g.home_team) | set(g.away_team)) for div, g in dom.groupby("div")}
    out = {}
    for name, cc in set(zip(cups.home, cups.hc)) | set(zip(cups.away, cups.ac)):
        div = COUNTRY_DIV.get(cc)
        if not div:
            continue
        cands = by_div[div]
        p = short(name)
        hit = ALIAS.get(p) or ALIAS.get(plain(name))
        if hit not in cands:
            best = difflib.get_close_matches(p, [short(c) for c in cands], n=1, cutoff=0.72)
            hit = next((c for c in cands if short(c) == best[0]), None) if best else None
        out[(name, cc)] = hit
    return out


# ---------------- Modeller ----------------
def probs(d, theta):
    ph = 1 / (1 + 10 ** (-(d - theta) / 400)); pa = 1 / (1 + 10 ** (-(-d - theta) / 400))
    return np.array([ph, max(1e-6, 1 - ph - pa), pa])


def run(cups, feats, model, par):
    """Tarih sırasıyla tahmin → sonra güncelle. Döner: her maç için olasılık vektörü."""
    L, E = {}, {}
    H, theta, s, KL, KE = par["H"], par["theta"], par.get("s", 0.0), par.get("KL", 0.0), par.get("KE", 0.0)
    out = []
    for i, r in enumerate(cups.itertuples()):
        dh, da = feats[i]
        Rh = L.get(r.hc, 0.0) if model >= 1 else 0.0
        Ra = L.get(r.ac, 0.0) if model >= 1 else 0.0
        if model >= 2:
            Rh += s * (dh or 0.0); Ra += s * (da or 0.0)
        if model >= 3:
            Rh += E.get(r.home, 0.0); Ra += E.get(r.away, 0.0)
        d = Rh - Ra + (0.0 if r.neutral else H)
        p = probs(d, theta)
        out.append(p)
        y = 1.0 if r.hg > r.ag else 0.5 if r.hg == r.ag else 0.0
        e = 1 / (1 + 10 ** (-d / 400))
        if model >= 1 and r.hc != r.ac:
            L[r.hc] = L.get(r.hc, 0.0) + KL * (y - e); L[r.ac] = L.get(r.ac, 0.0) - KL * (y - e)
        if model >= 3:
            E[r.home] = E.get(r.home, 0.0) + KE * (y - e); E[r.away] = E.get(r.away, 0.0) - KE * (y - e)
    return np.array(out), L


def scores(P, cups, mask):
    Y = np.eye(3)[np.where(cups.hg > cups.ag, 0, np.where(cups.hg == cups.ag, 1, 2))]
    P, Y = P[mask], Y[mask]
    rps = (((np.cumsum(P, 1)[:, :2] - np.cumsum(Y, 1)[:, :2]) ** 2).sum(1) / 2)
    ll = -np.log(np.clip((P * Y).sum(1), 1e-9, 1))
    return rps, ll


def base_rates(cups, mask):
    Y = np.eye(3)[np.where(cups.hg > cups.ag, 0, np.where(cups.hg == cups.ag, 1, 2))]
    return Y[mask].mean(0)


def tune(cups, feats, model, dev):
    grid = {"H": [20, 40, 60, 80], "theta": [60, 80, 100, 120]}
    if model >= 1:
        grid["KL"] = [4, 8, 16, 24, 32]
    if model >= 2:
        grid["s"] = [0.0, 0.25, 0.5, 0.75, 1.0, 1.25]
    if model >= 3:
        grid["KE"] = [5, 10, 20, 30]
    best = None
    for vals in itertools.product(*grid.values()):
        par = dict(zip(grid.keys(), vals))
        P, _ = run(cups, feats, model, par)
        r = scores(P, cups, dev)[0].mean()
        if best is None or r < best[0]:
            best = (r, par)
    return best[1]


def main(open_test: bool = False):
    cups = load_cups()
    dom = load_domestic()
    hist = domestic_elo(dom)
    names = build_names(cups, dom)
    feats, cov = [], {"ligi_kapsanan_takım_maçı": 0, "lig_puanı_bulunan": 0}
    for r in cups.itertuples():
        f = []
        for t, c in ((r.home, r.hc), (r.away, r.ac)):
            div, nm = COUNTRY_DIV.get(c), names.get((t, c))
            v = rating_before(hist, (div, nm), pd.Timestamp(r.date)) if (div and nm) else None
            if div:
                cov["ligi_kapsanan_takım_maçı"] += 1
                cov["lig_puanı_bulunan"] += v is not None
            f.append(v)
        feats.append(f)
    scored = cups.season >= "2018-19"
    dev = (cups.season.isin(DEV)).values
    test = (cups.season.isin(TEST)).values
    rep = {"veri": {"Avrupa_maçı": len(cups), "kupa_sezon": {f"{c} {se}": int(n) for (c, se), n in cups.groupby(["comp", "season"]).size().items()},
                    "lig_maçı": len(dom), "lig_sezonları": sorted(dom["season"].astype(str).unique().tolist()) if "season" in dom else None,
                    "eşlenemeyen_takımlar": sorted({f"{n} ({c})" for (n, c), v in names.items() if v is None}),
                    **cov},
           "geliştirme_sezonları": DEV, "test_sezonları": TEST, "modeller": {}}
    br = base_rates(cups, dev)
    P0 = np.tile(br, (len(cups), 1))
    pars = {0: {}}
    for model in (1, 2, 3):
        pars[model] = tune(cups, feats, model, dev)
    names_m = {0: "M0 taban oranlar", 1: "M1 ülke gücü", 2: "M2 lig içi güç + ülke gücü", 3: "M3 M2 + takımın Avrupa düzeltmesi"}
    Ps = {0: P0}
    for model in (1, 2, 3):
        Ps[model], L = run(cups, feats, model, pars[model])
        if model == 2:
            rep["ülke_güçleri_son(Elo puanı, M2)"] = {k: round(v, 1) for k, v in sorted(L.items(), key=lambda x: -x[1]) if k in COUNTRY_DIV or abs(v) > 40}
    for model in (0, 1, 2, 3):
        rd, ld = scores(Ps[model], cups, dev)
        rep["modeller"][names_m[model]] = {"parametreler": pars[model], "geliştirme": {"n": int(dev.sum()), "RPS": round(float(rd.mean()), 4), "log_loss": round(float(ld.mean()), 4)}}
    # Geliştirme verisinde M2 − M1 farkının sezonlara göre tutarlılığı ve önyükleme aralığı
    r1, _ = scores(Ps[1], cups, dev); r2, _ = scores(Ps[2], cups, dev)
    rng = np.random.default_rng(11)
    dd = r2 - r1
    rep["geliştirme_M2_eksi_M1"] = {"RPS_farkı": round(float(dd.mean()), 4),
                                    "%95": [round(float(np.percentile([rng.choice(dd, len(dd)).mean() for _ in range(3000)], q)), 4) for q in (2.5, 97.5)],
                                    "sezonlara_göre": {s: round(float((scores(Ps[2], cups, dev & (cups.season == s).values)[0] - scores(Ps[1], cups, dev & (cups.season == s).values)[0]).mean()), 4) for s in DEV}}
    # Lig içi gücün Avrupa'ya yansıması: M1 artığına karşı lig içi fark (geliştirme verisi)
    xs, ys = [], []
    for i, r in enumerate(cups.itertuples()):
        if dev[i] and feats[i][0] is not None and feats[i][1] is not None:
            y = 1.0 if r.hg > r.ag else 0.5 if r.hg == r.ag else 0.0
            xs.append(feats[i][0] - feats[i][1]); ys.append(y - (Ps[1][i][0] + 0.5 * Ps[1][i][1]))
    if xs:
        xs, ys = np.array(xs), np.array(ys)
        rep["lig_içi_güç_yansıması"] = {"n": len(xs), "korelasyon(lig_içi_fark, M1_artığı)": round(float(np.corrcoef(xs, ys)[0, 1]), 3),
                                         "100_Elo_lig_içi_fark_başına_beklenen_puan_artışı": round(float(np.polyfit(xs, ys, 1)[0] * 100), 3)}
    if open_test:
        res = {}
        for model in (0, 1, 2, 3):
            rt, lt = scores(Ps[model], cups, test)
            res[names_m[model]] = {"n": int(test.sum()), "RPS": round(float(rt.mean()), 4), "log_loss": round(float(lt.mean()), 4)}
        a, _ = scores(Ps[2], cups, test); b, _ = scores(Ps[1], cups, test); c, _ = scores(Ps[0], cups, test)
        bs = lambda d: [round(float(np.percentile([rng.choice(d, len(d)).mean() for _ in range(4000)], q)), 4) for q in (2.5, 97.5)]  # noqa: E731
        res["M2_eksi_M1"] = {"RPS_farkı": round(float((a - b).mean()), 4), "%95": bs(a - b)}
        res["M2_eksi_M0"] = {"RPS_farkı": round(float((a - c).mean()), 4), "%95": bs(a - c)}
        m3, _ = scores(Ps[3], cups, test)
        res["M3_eksi_M2"] = {"RPS_farkı": round(float((m3 - a).mean()), 4), "%95": bs(m3 - a)}
        res["sezonlara_göre_M2_eksi_M1"] = {s: round(float((scores(Ps[2], cups, test & (cups.season == s).values)[0] - scores(Ps[1], cups, test & (cups.season == s).values)[0]).mean()), 4) for s in TEST}
        P = Ps[2][test]; Y = np.eye(3)[np.where(cups.hg > cups.ag, 0, np.where(cups.hg == cups.ag, 1, 2))][test]
        res["kalibrasyon_M2_ev"] = [{"aralık": f"{lo:.1f}–{hi:.1f}", "n": int(((P[:, 0] >= lo) & (P[:, 0] < hi)).sum()),
                                     "ort": round(float(P[(P[:, 0] >= lo) & (P[:, 0] < hi), 0].mean()), 3),
                                     "gerçek": round(float(Y[(P[:, 0] >= lo) & (P[:, 0] < hi), 0].mean()), 3)}
                                    for lo, hi in zip(np.arange(0, 1, .2), np.arange(.2, 1.01, .2)) if ((P[:, 0] >= lo) & (P[:, 0] < hi)).sum() >= 10]
        rep["bağımsız_test"] = res
    return rep


if __name__ == "__main__":
    r = main(open_test="--test" in sys.argv)
    out = os.path.join(HERE, "results", "euro_crossleague" + ("_test" if "--test" in sys.argv else "_dev") + ".json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(r, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: v for k, v in r.items() if k != "veri"}, ensure_ascii=False, indent=1, default=str)[:3500])
    print("eşlenemeyen:", len(r["veri"]["eşlenemeyen_takımlar"]), r["veri"]["eşlenemeyen_takımlar"][:60])
    print({k: v for k, v in r["veri"].items() if k in ("Avrupa_maçı", "lig_maçı", "ligi_kapsanan_takım_maçı", "lig_puanı_bulunan")})
