"""football-data.co.uk CSV dosyalarını proje şemasına çevirir.

Kaynağın kendi notlarından (notes.txt) bilinenler ve bilinmeyenler:

- `Time` = başlama saati; SAAT DİLİMİ BELİRTİLMEMİŞ. 2019/20 öncesi dosyalarda saat yok.
  Bu yüzden `kickoff` gün düzeyinde kesin kabul edilir ve `kickoff_precision`
  sütunu ("gün" / "saat, dilim bilinmiyor") ile işaretlenir.
- Normal oranlar "hafta sonu maçları için cuma öğleden sonra, hafta içi maçları
  için salı öğleden sonra" toplanır. Bu bir TOPLAMA POLİTİKASIDIR, satır bazında
  kayıt zamanı değildir. `odds_known_at` bu yüzden BOŞ bırakılır; politika
  `odds_timing_note` sütununda metin olarak taşınır.
- Kapanış oranları (…C… sütunları) maç başlangıcına aittir; tahmin girdisi
  olarak kullanılamaz, yalnızca piyasa referansı olarak değerlendirmede kullanılır.
"""
from __future__ import annotations

import io

import pandas as pd

ODDS_SETS = [("AvgH", "AvgD", "AvgA"), ("BbAvH", "BbAvD", "BbAvA"), ("B365H", "B365D", "B365A")]
CLOSE_SETS = [("AvgCH", "AvgCD", "AvgCA"), ("B365CH", "B365CD", "B365CA")]
ODDS_POLICY = ("Kaynak politikası: hafta sonu maçları cuma, hafta içi maçları salı öğleden sonra toplanır "
               "(satır bazında kayıt zamanı yok)")

# Aynı kulübün kaynakta farklı yazılan adları. Her satır gerekçesiyle; gözden geçirilebilir.
TEAM_ALIASES = {
    "Erzurum BB": ("Erzurumspor", "BB Erzurumspor 2022'de Erzurumspor FK adını aldı; aynı kulüp."),
}

LEAGUE_NAMES = {"T1": "Süper Lig", "E0": "Premier League", "SP1": "La Liga", "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1",
                "E1": "Championship", "SP2": "La Liga 2", "I2": "Serie B", "D2": "2. Bundesliga", "F2": "Ligue 2",
                "E2": "League One", "E3": "League Two", "SC0": "İskoçya Premiership", "SC1": "İskoçya Championship",
                "SC2": "İskoçya League One", "SC3": "İskoçya League Two", "B1": "Belçika Pro League", "N1": "Eredivisie",
                "P1": "Primeira Liga", "G1": "Yunanistan Super League"}


MATCH_STATS = {"ht_home_goals": "HTHG", "ht_away_goals": "HTAG", "home_shots": "HS", "away_shots": "AS",
               "home_sot": "HST", "away_sot": "AST", "home_corners": "HC", "away_corners": "AC",
               "home_fouls": "HF", "away_fouls": "AF", "home_yellow": "HY", "away_yellow": "AY",
               "home_red": "HR", "away_red": "AR"}


def _pick(df: pd.DataFrame, sets) -> tuple | None:
    for s in sets:
        if all(c in df.columns for c in s):
            return s
    return None


def convert(csv_text: str, season: str, source_name: str = "football-data.co.uk") -> pd.DataFrame:
    raw = pd.read_csv(io.StringIO(csv_text.lstrip("﻿")), encoding_errors="replace")
    raw = raw.dropna(how="all")
    raw = raw[raw["Div"].notna()].reset_index(drop=True)
    date = pd.to_datetime(raw["Date"], dayfirst=True, errors="coerce", format="mixed")
    has_time = "Time" in raw.columns
    if has_time:
        t = pd.to_timedelta(raw["Time"].astype(str).str.strip() + ":00", errors="coerce")
        kickoff = date + t.fillna(pd.Timedelta(0))
        precision = t.notna().map({True: "saat, dilim bilinmiyor", False: "gün"})
    else:
        kickoff = date
        precision = pd.Series("gün", index=raw.index)
    # Saat dilimi bilinmediği için UTC etiketi yalnızca teknik bir zorunluluktur;
    # kesinlik sütunu, değerin gün düzeyinde güvenilir olduğunu belirtir.
    kickoff = kickoff.dt.tz_localize("UTC")

    div = str(raw["Div"].iloc[0]) if len(raw) else "?"
    home = raw["HomeTeam"].astype(str).str.strip().map(lambda t: TEAM_ALIASES.get(t, (t,))[0])
    away = raw["AwayTeam"].astype(str).str.strip().map(lambda t: TEAM_ALIASES.get(t, (t,))[0])
    out = pd.DataFrame({
        "match_id": [f"{div}-{season.replace('/', '')}-{d:%Y%m%d}-{h}-{a}".replace(" ", "_")
                     if pd.notna(d) else None for d, h, a in zip(date, home, away)],
        "league": LEAGUE_NAMES.get(div, div),
        "season": season,
        "kickoff": kickoff.map(lambda x: x.isoformat() if pd.notna(x) else None),
        "kickoff_precision": precision,
        "home_team": home,
        "away_team": away,
        "home_goals": pd.to_numeric(raw["FTHG"], errors="coerce") if "FTHG" in raw.columns else float("nan"),
        "away_goals": pd.to_numeric(raw["FTAG"], errors="coerce") if "FTAG" in raw.columns else float("nan"),
    })
    s = _pick(raw, ODDS_SETS)
    for dst, src in zip(["odds_home", "odds_draw", "odds_away"], s or (None,) * 3):
        out[dst] = pd.to_numeric(raw[src], errors="coerce") if src else pd.NA
    out["odds_source_columns"] = "/".join(s) if s else None
    out["odds_known_at"] = None  # bilinçli olarak boş: kaynakta yok
    out["odds_timing_note"] = ODDS_POLICY if s else None
    c = _pick(raw, CLOSE_SETS)
    for dst, src in zip(["close_home", "close_draw", "close_away"], c or (None,) * 3):
        out[dst] = pd.to_numeric(raw[src], errors="coerce") if src else pd.NA
    # Maç SONRASI istatistikler: yalnızca geçmiş maçlardan türetilen özelliklerde kullanılabilir,
    # aynı maçın tahmininde asla (sızıntı). Kaynakta yoksa boş kalır.
    for dst, src in MATCH_STATS.items():
        out[dst] = pd.to_numeric(raw[src], errors="coerce") if src in raw.columns else float("nan")
    out["match_status"], out["match_status_basis"] = _infer_status(out)
    out["source"] = source_name
    return out


def _infer_status(out: pd.DataFrame):
    """Hükmen sonuç çıkarımı: skor 3-0 / 0-3 VE o maç için hiç oran yok VE sezonun
    geri kalanında oran kapsamı yüksek (>= %90). Kaynakta hükmen bilgisi yoktur;
    bu bir çıkarımdır ve `match_status_basis` sütununda böyle işaretlenir."""
    no_odds = out[["odds_home", "odds_draw", "odds_away"]].isna().all(axis=1)
    score = out["home_goals"].notna() & out["away_goals"].notna()
    three_nil = score & (((out["home_goals"] == 3) & (out["away_goals"] == 0)) | ((out["home_goals"] == 0) & (out["away_goals"] == 3)))
    coverage = 1 - no_odds[score].mean() if score.any() else 0
    forfeit = three_nil & no_odds & (coverage >= 0.9)
    status = pd.Series("oynandı", index=out.index).where(~forfeit, "hükmen")
    status = status.where(score | forfeit, "oynanmadı")
    basis = pd.Series("kaynak skoru", index=out.index).where(~forfeit, "çıkarım: 3-0 skor + oran yok")
    basis = basis.where(score | forfeit, "skor yok")
    return status, basis


def is_football_data(csv_text: str) -> bool:
    head = csv_text.lstrip("\ufeff").split("\n", 1)[0]
    return head.startswith("Div,") and "HomeTeam" in head


def infer_season(csv_text: str) -> str:
    """Sezonu maç tarihlerinden çıkarır (Temmuz ve sonrası = yeni sezon)."""
    raw = pd.read_csv(io.StringIO(csv_text.lstrip("\ufeff")), usecols=["Date"])
    d = pd.to_datetime(raw["Date"], dayfirst=True, errors="coerce", format="mixed").dropna()
    y = int(d.min().year if d.min().month >= 7 else d.min().year - 1)
    return f"{y}/{y + 1}"


def convert_auto(texts: list) -> pd.DataFrame:
    """Birden çok football-data dosyasını (sezon/fikstür) birleştirir; fikstürdeki
    maç sonuç dosyasında da varsa sonuç dosyasındaki satır tutulur."""
    parts = []
    divs_of = [set(pd.read_csv(io.StringIO(t.lstrip("\ufeff")), usecols=["Div"])["Div"].dropna()) for t in texts]
    has_result = [_has_results(t) for t in texts]
    # Fikstür dosyası birçok lig içerir: yalnızca sonuç verisi yüklenmiş ligler alınır.
    result_divs = set().union(*[d for d, r in zip(divs_of, has_result) if r]) if any(has_result) else set().union(*divs_of)
    for t, divs in zip(texts, divs_of):
        for div in sorted(divs & result_divs):
            sub = _filter_div(t, div)
            parts.append(convert(sub, infer_season(sub)))
    out = pd.concat(parts, ignore_index=True)
    out = out.sort_values("home_goals", na_position="last").drop_duplicates("match_id", keep="first")
    return out.sort_values("kickoff").reset_index(drop=True)


def _has_results(csv_text: str) -> bool:
    head = csv_text.lstrip("\ufeff").split("\n", 1)[0].split(",")
    return "FTHG" in head


def _filter_div(csv_text: str, div: str) -> str:
    lines = csv_text.lstrip("\ufeff").splitlines()
    return "\n".join([lines[0]] + [ln for ln in lines[1:] if ln.startswith(div + ",")]) + "\n"


def load_many(files: dict) -> pd.DataFrame:
    """files: {"2023/2024": csv_text, ...}"""
    return pd.concat([convert(t, s) for s, t in files.items()], ignore_index=True)


def season_code(start_year: int) -> str:
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"
