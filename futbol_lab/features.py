"""Maç öncesi özellikler: yalnızca maç anında gerçekten bilinebilecek bilgiden.

Her maç için takım gücü (Elo) ve son form, o maçtan ÖNCE sonucu bilinir hale
gelmiş maçlardan hesaplanır. Sonucun ne zaman bilindiğine dair kayıt yoksa
"başlama + 2s15dk" çıkarımı kullanılır ve bu, kaynak sütununda
`çıkarım` olarak açıkça işaretlenir; known_at alanına yazılmaz.
"""
from __future__ import annotations

import heapq
from collections import defaultdict, deque
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from .schema import RESULT_AVAILABILITY_LAG

ELO_START = 1500.0
ELO_K = 20.0
ELO_HOME = 60.0
FORM_N = 5

FEATURES_BASE = ["elo_diff", "form_pts_diff", "form_gd_diff"]
FEATURES_ODDS = ["mkt_p_home", "mkt_p_draw", "mkt_p_away"]


def _goal_mult(gd: int) -> float:
    gd = abs(gd)
    return 1.0 if gd <= 1 else (1.5 if gd == 2 else (11 + gd) / 8)


@dataclass(frozen=True)
class EloConfig:
    """Takım gücü hesabının ayarları.

    season_carry: yeni sezona geçerken gücün ne kadarının korunduğu
        (1.0 = hiç ortalamaya dönüş yok; 0.8 = %20'si ortalamaya çekilir).
    promoted_start: önceki sezon ligde olmayan takımın başlangıç gücü.
        "sabit" -> ELO_START; "düşenlerin_ortalaması" -> bir önceki sezon
        ligden düşen takımların son güçlerinin ortalaması.
    """
    k: float = ELO_K
    home: float = ELO_HOME
    season_carry: float = 1.0
    promoted_start: str = "sabit"

    def to_dict(self) -> dict:
        return asdict(self)


def _available_from(r) -> pd.Timestamp:
    """Sonucun özellik hesabında kullanılabileceği en erken an (ÇIKARIM, known_at değil).

    Başlama saati kesin değilse (yalnızca gün ya da saat dilimi bilinmiyor) sonuç
    ancak ertesi gün başından itibaren kullanılır: aynı gün oynanan maçlar
    birbirinin girdisi olamaz.
    """
    prec = getattr(r, "kickoff_precision", None)
    if isinstance(prec, str) and prec != "tam":
        return r.kickoff.floor("D") + pd.Timedelta(days=1)
    return r.kickoff + RESULT_AVAILABILITY_LAG


def is_played(df: pd.DataFrame) -> pd.Series:
    """Sahada oynanmış ve skoru bilinen maçlar (hükmen sonuçlar hariç)."""
    played = df["home_goals"].notna() & df["away_goals"].notna()
    if "match_status" in df.columns:
        played &= df["match_status"].fillna("oynandı").eq("oynandı")
    return played


def build_features(df: pd.DataFrame, use_odds: str = "verified_only", elo_cfg: EloConfig | None = None) -> pd.DataFrame:
    """use_odds: 'none' | 'verified_only' (zamanı kayıtlı ve maç öncesi) .

    Zamanı bilinmeyen oranlar varsayılan olarak modele girmez. Hükmen
    sonuçlar (match_status != 'oynandı') güç ve form hesabına girmez.
    """
    cfg = elo_cfg or EloConfig()
    d = df.sort_values(["kickoff", "match_id"]).reset_index(drop=True).copy()
    played_mask = is_played(d).to_numpy()
    elo = defaultdict(lambda: ELO_START)
    form = defaultdict(lambda: deque(maxlen=FORM_N))
    pending: list = []  # yığın: (kullanılabilir_an, sıra, ev, dep, hg, ag)

    # Katılımcılar lig + sezon bazında; sezon geçişleri her lig için ayrı izlenir.
    keys = d[["league", "season"]].astype(str).agg("|".join, axis=1).to_numpy()
    teams_of: dict = {}
    for key, h, a in zip(keys, d["home_team"], d["away_team"]):
        teams_of.setdefault(key, set()).update((h, a))
    current_season: dict = {}

    rows = []
    for i, r in enumerate(d.itertuples(index=False)):
        # Bu maçın başlamasından önce sonucu kullanılabilir hale gelmiş maçları işle.
        while pending and pending[0][0] <= r.kickoff:
            _, _, h, a, hg, ag = heapq.heappop(pending)
            exp_h = 1 / (1 + 10 ** ((elo[a] - elo[h] - cfg.home) / 400))
            s_h = 1.0 if hg > ag else (0.5 if hg == ag else 0.0)
            delta = cfg.k * _goal_mult(int(hg - ag)) * (s_h - exp_h)
            elo[h] += delta
            elo[a] -= delta
            form[h].append((3 if hg > ag else 1 if hg == ag else 0, hg - ag))
            form[a].append((3 if ag > hg else 1 if hg == ag else 0, ag - hg))

        league, key = str(r.league), keys[i]
        if current_season.get(league) != key:
            # Sezon geçişi: katılımcı listesi sezon başında bilinir (fikstür ilan edilir).
            prev = current_season.get(league)
            current_season[league] = key
            if prev is not None:
                now, before = teams_of[key], teams_of[prev]
                relegated = before - now
                promoted = now - before
                for t in before & now:
                    elo[t] = ELO_START + cfg.season_carry * (elo[t] - ELO_START)
                start = ELO_START
                if cfg.promoted_start == "düşenlerin_ortalaması" and relegated:
                    start = float(np.mean([elo[t] for t in relegated]))
                for t in promoted:
                    elo[t] = start
                    form[t].clear()

        fh, fa = form[r.home_team], form[r.away_team]
        rows.append({
            "elo_home": elo[r.home_team],
            "elo_away": elo[r.away_team],
            "elo_diff": elo[r.home_team] + cfg.home - elo[r.away_team],
            "form_pts_diff": (np.mean([x[0] for x in fh]) if fh else 1.4) - (np.mean([x[0] for x in fa]) if fa else 1.4),
            "form_gd_diff": (np.mean([x[1] for x in fh]) if fh else 0.0) - (np.mean([x[1] for x in fa]) if fa else 0.0),
            "history_home": len(fh),
            "history_away": len(fa),
        })
        if played_mask[i]:
            heapq.heappush(pending, (_available_from(r), i, r.home_team, r.away_team, r.home_goals, r.away_goals))

    feats = pd.concat([d, pd.DataFrame(rows)], axis=1)
    if "kickoff_precision" in feats.columns:
        feats["result_timing_basis"] = np.where(
            feats["kickoff_precision"].fillna("tam").eq("tam"), "çıkarım: başlama + 2s15dk", "çıkarım: ertesi gün")
    else:
        feats["result_timing_basis"] = "çıkarım: başlama + 2s15dk"
    feats["is_played"] = played_mask

    odds = feats[["odds_home", "odds_draw", "odds_away"]]
    inv = 1.0 / odds
    p = inv.div(inv.sum(axis=1), axis=0)
    verified = odds.notna().all(axis=1) & feats["odds_known_at"].notna() & (feats["odds_known_at"] <= feats["kickoff"])
    feats["odds_timing"] = np.where(
        odds.isna().any(axis=1), "oran yok",
        np.where(verified, "doğrulanmış", np.where(feats["odds_known_at"].isna(), "bilinmiyor", "maç sonrası")),
    )
    usable = verified if use_odds == "verified_only" else pd.Series(False, index=feats.index)
    for col, src in zip(FEATURES_ODDS, ["odds_home", "odds_draw", "odds_away"]):
        feats[col] = p[src].where(usable)
    return feats
