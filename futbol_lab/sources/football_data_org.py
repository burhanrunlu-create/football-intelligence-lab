"""football-data.org (v4, ücretsiz paket) verisi — Cloudflare işçisinin önbelleğinden okunur.

API anahtarı yalnızca Cloudflare gizli değişkenindedir; bu modül anahtar görmez ve football-data.org'a doğrudan istek yapmaz.
İşçinin uçları: /fd/matches (−3…+6 gün fikstür ve sonuç), /fd/season?comp=XX (sezonun bütün maçları), /fd/standings, /fd/status.

Kullanım alanları:
* fikstür: football-data.co.uk fixtures.csv gecikirse veya eksikse yaklaşan maçlar bu kaynaktan gelir (oran içermez);
* sonuç: kör testlerde ek doğrulama kaynağı (ücretsiz pakette sonuçlar gecikmeli: yaklaşık günde bir güncellenir);
* geçmiş: sezon dosyası henüz güncellenmemiş son maçların sonuçları (yalnızca skor ve ilk yarı; şut/kart/oran yok);
* puan durumu ve Şampiyonlar Ligi maçları (CL için doğrulanmış tahmin modeli yok: yalnızca fikstür/sonuç olarak tutulur).

Takım adları ligin football-data.co.uk adlarına birebir eşlenir (results_feed.team_map); eşlenemeyen maç kullanılmaz,
yanlış eşleme yerine eksik kalır.
"""
from __future__ import annotations

import io
import json
import urllib.request

import pandas as pd

from futbol_lab.results_feed import team_map

WORKER = "https://futbol-lab-canli.burhan-r-unlu.workers.dev"
DIV_OF = {"PL": "E0", "ELC": "E1", "BL1": "D1", "SA": "I1", "PD": "SP1", "FL1": "F1", "DED": "N1", "PPL": "P1"}
COMP_OF = {v: k for k, v in DIV_OF.items()}
# Kısa adlardan benzerlikle bulunamayan bilinen farklar (football-data.org kısa adı → football-data.co.uk adı).
ALIASES = {"Atleti": "Ath Madrid", "Athletic": "Ath Bilbao", "Man United": "Man United", "Man City": "Man City", "Nottingham": "Nott'm Forest",
           "Brighton Hove": "Brighton", "Wolverhampton": "Wolves", "Sheffield Wed": "Sheffield Weds", "Vitória SC": "Guimaraes",
           "SL Benfica": "Benfica", "Sporting CP": "Sp Lisbon", "Estrela": "Estrela", "Amadora": "Estrela", "Real Betis": "Betis",
           "Real Sociedad": "Sociedad", "Celta": "Celta", "Rayo Vallecano": "Vallecano", "Inter": "Inter", "AC Milan": "Milan",
           "PSG": "Paris SG", "Bayern": "Bayern Munich", "Leverkusen": "Leverkusen", "M'gladbach": "M'gladbach", "Frankfurt": "Ein Frankfurt",
           "PSV": "PSV Eindhoven", "AZ": "AZ Alkmaar", "Sparta": "Sparta Rotterdam", "Spartak": "Spartak"}
CO_UK_COLS = ["Div", "Date", "Time", "HomeTeam", "AwayTeam"]


def get_json(path: str, timeout: int = 60):
    req = urllib.request.Request(WORKER + path, headers={"User-Agent": "futbol-lab-bulletin (research, non-commercial)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def name_map(div: str, ref_names: list, fd_matches: list) -> dict:
    """football-data.org kısa adı → football-data.co.uk adı (bu ligin bilinen takımlarıyla)."""
    ref = sorted(set(n for n in ref_names if isinstance(n, str)))
    src = sorted({m[k] for m in fd_matches if m.get("div") == div for k in ("ev", "deplasman") if m.get(k)})
    out = {s: ALIASES[s] for s in src if ALIASES.get(s) in ref}
    rest_ref = [r for r in ref if r not in out.values()]
    out.update(team_map(rest_ref, [s for s in src if s not in out]))
    # tam adla ikinci deneme (ör. "Hull City" / "Hull")
    full = {m["ev"]: m.get("ev_tam") for m in fd_matches if m.get("div") == div}
    full.update({m["deplasman"]: m.get("deplasman_tam") for m in fd_matches if m.get("div") == div})
    left = [s for s in src if s not in out and full.get(s)]
    if left:
        rest_ref = [r for r in ref if r not in out.values()]
        by_full = team_map(rest_ref, [full[s] for s in left])
        for s in left:
            if full[s] in by_full:
                out[s] = by_full[full[s]]
    return out


def _uk_date_time(utc_iso: str) -> tuple[str, str]:
    t = pd.Timestamp(utc_iso).tz_convert("Europe/London")
    return t.strftime("%d/%m/%Y"), t.strftime("%H:%M")


def fixture_rows(div: str, ref_names: list, fd_matches: list, start: pd.Timestamp, end: pd.Timestamp,
                 existing: set | None = None) -> tuple[pd.DataFrame, dict]:
    """Bu lig için başlamamış football-data.org maçlarını football-data.co.uk fikstür biçiminde döndürür.

    existing: zaten fixtures.csv'de olan (ev, deplasman) çiftleri — tekrar eklenmez (co.uk satırı oranları taşıdığı için öncelikli).
    Dönüş: (satırlar, rapor) — rapor eşlenemeyen takımları ve atlanan maçları sayar.
    """
    nm = name_map(div, ref_names, fd_matches)
    rows, unmapped, dup = [], set(), 0
    for m in fd_matches:
        if m.get("div") != div or m.get("durum") != "başlamadı" or not m.get("başlama"):
            continue
        t = pd.Timestamp(m["başlama"])
        if not (start <= t <= end):
            continue
        h, a = nm.get(m["ev"]), nm.get(m["deplasman"])
        if not h or not a:
            unmapped |= {x for x, y in ((m["ev"], h), (m["deplasman"], a)) if not y}
            continue
        if existing and (h, a) in existing:
            dup += 1
            continue
        d, tm = _uk_date_time(m["başlama"])
        rows.append({"Div": div, "Date": d, "Time": tm, "HomeTeam": h, "AwayTeam": a})
    return pd.DataFrame(rows, columns=CO_UK_COLS), {"eklenen": len(rows), "fixtures.csv_ile_aynı": dup, "eşlenemeyen_takımlar": sorted(unmapped)}


def to_csv_text(header_cols: list, df: pd.DataFrame) -> str:
    """co.uk fikstür başlığıyla uyumlu CSV metni (eksik sütunlar boş)."""
    return df.reindex(columns=header_cols).to_csv(index=False)


def recent_results(div: str, ref_names: list, season_matches: list, after: pd.Timestamp) -> pd.DataFrame:
    """Sezon dosyasında henüz olmayan (after'dan sonra) biten maçlar: co.uk sonuç biçiminde (FTHG/FTAG/HTHG/HTAG)."""
    nm = name_map(div, ref_names, season_matches)
    rows = []
    for m in season_matches:
        if m.get("durum") != "bitti" or not m.get("ms") or pd.Timestamp(m["başlama"]) <= after:
            continue
        h, a = nm.get(m["ev"]), nm.get(m["deplasman"])
        if not h or not a:
            continue
        d, tm = _uk_date_time(m["başlama"])
        hg, ag = m["ms"]
        r = {"Div": div, "Date": d, "Time": tm, "HomeTeam": h, "AwayTeam": a, "FTHG": hg, "FTAG": ag,
             "FTR": "H" if hg > ag else "A" if hg < ag else "D"}
        if m.get("iy"):
            r.update({"HTHG": m["iy"][0], "HTAG": m["iy"][1], "HTR": "H" if m["iy"][0] > m["iy"][1] else "A" if m["iy"][0] < m["iy"][1] else "D"})
        rows.append(r)
    return pd.DataFrame(rows)


def read_csv_text(t: str) -> pd.DataFrame:
    return pd.read_csv(io.StringIO(t.lstrip("﻿")))


# Kaynakla doğrulanmış puan düzeltmeleri (ceza). Yalnızca iki bağımsız kaynakla teyit edilenler girilir;
# varsayım ya da tek kaynak yeterli değildir. Anahtar: (div, sezon başlangıç yılı, takım adı football-data.co.uk yazımıyla).
PUAN_DÜZELTMELERİ = {
    ("E1", 2026, "Southampton"): {"puan": -4, "neden": "EFL kuralları ihlali (izinsiz antrenman çekimi)",
                                  "kaynaklar": ["football-data.org puan durumu (G-B-M ve goller co.uk ile aynı, puan 4 eksik)",
                                                "Wikipedia: 2026–27 EFL Championship, puan silme notu (BBC Sport kaynaklı)"],
                                  "doğrulandı": "2026-12-15"},
}


def standings_check(div: str, played: pd.DataFrame, standings: dict) -> dict:
    """football-data.co.uk sonuçlarından hesaplanan puan tablosu ile football-data.org puan durumunu karşılaştırır.

    Yalnızca iki kaynakta aynı sayıda maç oynamış takımlar karşılaştırılır (biri daha güncelse fark doğaldır).
    played: normalize edilmiş, bu sezonun oynanmış maçları (home_team, away_team, home_goals, away_goals).
    """
    tabs = (standings or {}).get("tablolar") or []
    if not tabs or played is None or not len(played):
        return {"durum": "karşılaştırılamadı"}
    rows = tabs[0]["sıra"]
    ref = sorted(set(played.home_team) | set(played.away_team))
    fake = [{"div": div, "ev": r["takım"], "deplasman": r["takım"], "ev_tam": r.get("takım_tam"), "deplasman_tam": r.get("takım_tam")} for r in rows]
    nm = name_map(div, ref, fake)
    pts, gp = {}, {}
    for x in played.itertuples():
        h, a = int(x.home_goals), int(x.away_goals)
        for t, s in ((x.home_team, 3 if h > a else 1 if h == a else 0), (x.away_team, 3 if a > h else 1 if h == a else 0)):
            pts[t] = pts.get(t, 0) + s
            gp[t] = gp.get(t, 0) + 1
    same, diff, newer, adjusted = 0, [], 0, []
    for r in rows:
        t = nm.get(r["takım"])
        if t is None or t not in gp:
            continue
        if gp[t] != r["o"]:
            newer += 1
            continue
        if pts[t] == r["p"]:
            same += 1
            continue
        adj = PUAN_DÜZELTMELERİ.get((div, int(standings.get("sezon") or 0), t))
        if adj and pts[t] + adj["puan"] == r["p"]:
            adjusted.append({"takım": t, "sonuçlardan_puan": pts[t], "düzeltme": adj["puan"], "football-data.org_puan": r["p"], "neden": adj["neden"], "kaynaklar": adj["kaynaklar"]})
        else:
            diff.append({"takım": t, "co.uk_puan": pts[t], "football-data.org_puan": r["p"], "maç": r["o"],
                         "not": "Doğrulanmış bir düzeltme kaydı yok; olası puan silme varsayılmaz, çelişki olarak kalır."})
    return {"durum": "çelişki var" if diff else "tutarlı", "aynı_maç_sayısında_eşleşen": same, "çelişkiler": diff,
            "doğrulanmış_puan_düzeltmeleri": adjusted, "maç_sayısı_farklı(biri_daha_güncel)": newer}
