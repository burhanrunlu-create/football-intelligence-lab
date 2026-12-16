"""Günün bülteni: yaklaşan maçlar için doğrulanmış seçenek türlerinin olasılıkları, gerekçeleri, riskleri,
belirsizliği ve veri yeterliliği; skor tahminleri ve parasız simülasyon kombinasyonları.

Burada model AYARI yapılmaz: sürümler ve parametreler geliştirme verisinde seçilmiş, seçenek türlerinin
yayınlanabilirliği research/selection_validation.py ile belirlenmiştir. Doğrulanmamış bir tür için olasılık üretilmez.
Gerekçe ve risk metinleri yalnızca bu maç için hesaplanan sayılardan kurulur.
"""
from __future__ import annotations

from itertools import combinations
from math import lgamma

import numpy as np
import pandas as pd

from .markets import dixon_coles, joint
from .schema import normalize
from .versions import VERSIONS, incumbent_for, incumbent_status

CORNER_LINES, CARD_LINES = (8.5, 9.5, 10.5, 11.5), (2.5, 3.5, 4.5, 5.5)
GOAL_TYPES = {"KG Var", "KG Yok"} | {f"{k},5 {s}" for k in range(5) for s in ("Üst", "Alt")} | \
    {"İY 1", "İY X", "İY 2", "İY 0,5 Üst", "İY 1,5 Üst", "2Y 0,5 Üst", "2Y 1,5 Üst", "Ev 0,5 Üst", "Ev 1,5 Üst", "Dep 0,5 Üst", "Dep 1,5 Üst"}
RESULT_TYPES = {"MS 1", "MS X", "MS 2", "ÇŞ 1X", "ÇŞ 12", "ÇŞ X2"}


def category(sel: str) -> str:
    if sel.startswith("MS"):
        return "Maç sonucu"
    if sel.startswith("ÇŞ"):
        return "Çifte şans"
    if sel.startswith("KG"):
        return "Karşılıklı gol"
    if sel.startswith("İY 0") or sel.startswith("İY 1,"):
        return "İlk yarı gol"
    if sel.startswith("İY"):
        return "İlk yarı sonucu"
    if sel.startswith("2Y"):
        return "İkinci yarı gol"
    if sel.startswith("Ev") or sel.startswith("Dep"):
        return "Takım golü"
    if sel.startswith("Korner"):
        return "Korner"
    if sel.startswith("Kart"):
        return "Kart"
    return "Alt/Üst"


def nb_sf(line: float, mu: float, r: float) -> float:
    k = np.arange(0, int(line) + 1)
    p = r / (r + mu)
    logpmf = np.array([lgamma(x + r) - lgamma(r) - lgamma(x + 1) for x in k]) + r * np.log(p) + k * np.log(1 - p)
    return float(1 - np.exp(logpmf).sum())


def fit_nb_r(mu: np.ndarray, y: np.ndarray) -> float:
    best, br = -np.inf, 10.0
    for r in [2, 3, 5, 8, 12, 20, 35, 60, 100, 1000]:
        p = r / (r + mu)
        ll = np.sum([lgamma(a + r) - lgamma(r) - lgamma(a + 1) for a in y]) + np.sum(r * np.log(p) + y * np.log(1 - p))
        if ll > best:
            best, br = ll, r
    return float(br)


def team_history(played: pd.DataFrame, team: str, before, n: int = 10) -> pd.DataFrame:
    """Takımın `before` gününden önceki son n maçı, takım bakışıyla."""
    m = played[((played["home_team"] == team) | (played["away_team"] == team)) & (played["kickoff"] < before)].tail(n)
    home = m["home_team"] == team
    g = lambda a, b: np.where(home, m[a], m[b]).astype(float)  # noqa: E731
    return pd.DataFrame({"tarih": m["kickoff"].dt.strftime("%d.%m"), "rakip": np.where(home, m["away_team"], m["home_team"]),
                         "iç_saha": home.to_numpy(), "attığı": g("home_goals", "away_goals"), "yediği": g("away_goals", "home_goals"),
                         "iy_attığı": g("ht_home_goals", "ht_away_goals"), "iy_yediği": g("ht_away_goals", "ht_home_goals"),
                         "korner_lehte": g("home_corners", "away_corners"), "korner_aleyhte": g("away_corners", "home_corners"),
                         "sarı": g("home_yellow", "away_yellow"), "rakip_sarı": g("away_yellow", "home_yellow")})


def _pts(h: pd.DataFrame) -> int:
    return int((3 * (h["attığı"] > h["yediği"]) + (h["attığı"] == h["yediği"])).sum())


SHADOW_H21_W, SHADOW_H21_K = 0.5, 100.0  # gölge aday H21 (aktif model değil)


def league_matches(df_raw: pd.DataFrame, now: pd.Timestamp, validation: dict, horizon_days: int = 3) -> list:
    """Bir ligin yaklaşan maçları için analiz kayıtları."""
    df = normalize(df_raw)
    league = df["league"].dropna().iloc[0]
    played_mask = df["home_goals"].notna() & df["away_goals"].notna()
    played = df[played_mask].sort_values("kickoff")
    today = now.tz_convert("UTC").floor("D")
    ko = pd.to_datetime(df["kickoff"], utc=True)
    # Başlamış maçlar maç öncesi tahmin olarak sunulmaz. Kaynak saati Birleşik Krallık saatidir (yazın UTC+1):
    # yaz saatinde bir saatlik kaymaya karşı başlama zamanından 1 saat önce listeden çıkarılır.
    up = df[~played_mask & (ko > now + pd.Timedelta(hours=1)) & (ko.dt.floor("D") <= today + pd.Timedelta(days=horizon_days))]
    if not len(up) or len(played) < 300:
        return []
    ids = up["match_id"].tolist()
    inc = incumbent_for(league)
    f1s = VERSIONS["v1s"].featurize(df, ids)
    f5 = VERSIONS["v5"].featurize(df, ids)
    train = played["match_id"].tolist()
    v1s, v1 = VERSIONS["v1s"], VERSIONS["v1"]
    v1s.fit(f1s, train)
    v1.fit(f1s, train)
    p1 = v1.predict(f1s, ids)
    p1s = v1s.predict(f1s, ids)
    p5 = f5.loc[ids, ["p_home", "p_draw", "p_away"]].to_numpy(float)
    pinc = {"v1": p1, "v8": (p1s + p5) / 2, "v6": (p1 + p5) / 2, "v5": p5}.get(inc, p1)
    # İlk yarı gol payı, korner/kart dağılım parametresi: yalnızca oynanmış maçlardan
    last = played[played["season"] == played["season"].iloc[-1]]
    tot = float(played["home_goals"].sum() + played["away_goals"].sum())
    f_first = float((played["ht_home_goals"].sum() + played["ht_away_goals"].sum()) / tot) if played["ht_home_goals"].notna().mean() > 0.8 else 0.44
    league_goals = float((last["home_goals"] + last["away_goals"]).mean())
    # v5g: toplam gol hedefleri için λ toplamı önceki tamamlanmış sezonun lig ortalamasına doğru w=0.5 büzülür
    # (research/preregistration_goal_calibration.md; onay: results/goal_calibration_confirm.json)
    seasons = sorted(played["season"].unique())
    prev_done = played[played["season"] == (seasons[-2] if len(seasons) > 1 else seasons[-1])]
    L_prev = float((prev_done["home_goals"] + prev_done["away_goals"]).mean())
    W_GOAL = float(validation.get("v5g_w", 0.5))
    rho = float(validation.get("skor_modelleri", {}).get("ρ(lig-sezon ortalaması)", 0.0))
    # GÖLGE (H21, aktif değil): büzme hedefi = sezon içi lig ortalaması ile önceki sezonun n/(n+k) karışımı.
    # Geliştirmede (21 lig, 2022/23–2024/25) seçildi: w=0.5, k=100 (research/results/weekly_2026_12_14.json);
    # ileriye dönük ön kayıt: research/preregistration_H21_shadow.md. Seçenekleri, listeyi ve kuponları ETKİLEMEZ.
    season_goals = (played["home_goals"] + played["away_goals"]).groupby(played["season"]).agg(["size", "mean"])
    out = []
    for i, mid in enumerate(ids):
        r = up[up["match_id"] == mid].iloc[0]
        day = r["kickoff"].floor("D")
        hh, ha = team_history(played, r["home_team"], day), team_history(played, r["away_team"], day)
        season_n = (int(((played["season"] == r["season"]) & ((played["home_team"] == r["home_team"]) | (played["away_team"] == r["home_team"]))).sum()),
                    int(((played["season"] == r["season"]) & ((played["home_team"] == r["away_team"]) | (played["away_team"] == r["away_team"]))).sum()))
        lh, la = float(f5.at[mid, "lambda_home"]), float(f5.at[mid, "lambda_away"])
        if not (np.isfinite(lh) and np.isfinite(la)) or len(hh) < 5 or len(ha) < 5:
            out.append({"match_id": mid, "lig": league, "başlama": str(r["kickoff"])[:16], "ev": r["home_team"], "deplasman": r["away_team"],
                        "veri_yeterliliği": "yetersiz", "not": "Takımlardan birinin yeterli geçmiş maçı yok; olasılık üretilmedi."})
            continue
        j = joint(lh, la, f_first)
        kg = (W_GOAL * (lh + la) + (1 - W_GOAL) * L_prev) / (lh + la)
        jg = joint(lh * kg, la * kg, f_first)
        n_cur = int(season_goals.at[r["season"], "size"]) if r["season"] in season_goals.index else 0
        L_mix = ((n_cur * float(season_goals.at[r["season"], "mean"]) if n_cur else 0.0) + SHADOW_H21_K * L_prev) / (n_cur + SHADOW_H21_K)
        lam_sh = SHADOW_H21_W * (lh + la) + (1 - SHADOW_H21_W) * L_mix
        p_sh = float(1 - np.exp(-lam_sh) * (1 + lam_sh + lam_sh ** 2 / 2))
        shadow = {"H21": {"tanım": "v5g, hedef = sezon içi lig ortalaması (k=100) — gölge, aktif değil", "kalibre_toplam_λ": round(lam_sh, 3),
                          "hedef_lig_golü": round(L_mix, 3), "sezon_maçı": n_cur, "2,5 Üst": round(p_sh, 4), "2,5 Alt": round(1 - p_sh, 4)}}
        ph, pdw, pa = (float(x) for x in pinc[i])
        P = {"MS 1": ph, "MS X": pdw, "MS 2": pa, "ÇŞ 1X": ph + pdw, "ÇŞ 12": ph + pa, "ÇŞ X2": pdw + pa,
             "KG Var": jg["karşılıklı_gol"], "KG Yok": 1 - jg["karşılıklı_gol"]}
        for k in range(5):
            P[f"{k},5 Üst"], P[f"{k},5 Alt"] = jg["üst"][f"{k}.5"], 1 - jg["üst"][f"{k}.5"]
        P["İY 1"], P["İY X"], P["İY 2"] = (float(x) for x in j["ilk_yarı"])
        h1m = j["ilk_yarı_skor"]
        h1g = jg["ilk_yarı_skor"]
        ii, jj = np.indices(h1g.shape)
        t1 = np.bincount((ii + jj).ravel(), weights=h1g.ravel())
        l2 = (lh + la) * kg * (1 - f_first)
        t2 = np.exp(-l2) * np.array([l2 ** k / np.exp(lgamma(k + 1)) for k in range(12)])
        sk = j["skor"]
        for k in (0, 1):
            P[f"İY {k},5 Üst"] = float(t1[k + 1:].sum())
            P[f"2Y {k},5 Üst"] = float(1 - t2[: k + 1].sum())
            P[f"Ev {k},5 Üst"] = float(sk[k + 1:, :].sum())
            P[f"Dep {k},5 Üst"] = float(sk[:, k + 1:].sum())
        cor = card = None
        if hh["korner_lehte"].notna().sum() >= 4 and ha["korner_lehte"].notna().sum() >= 4:
            cor = (hh["korner_lehte"].mean() + ha["korner_aleyhte"].mean()) / 2 + (ha["korner_lehte"].mean() + hh["korner_aleyhte"].mean()) / 2
            for ln in CORNER_LINES:
                u = nb_sf(ln, cor, 20.0)
                P[f"Korner {str(ln).replace('.', ',')} Üst"], P[f"Korner {str(ln).replace('.', ',')} Alt"] = u, 1 - u
        if hh["sarı"].notna().sum() >= 4 and ha["sarı"].notna().sum() >= 4:
            card = (hh["sarı"].mean() + ha["rakip_sarı"].mean()) / 2 + (ha["sarı"].mean() + hh["rakip_sarı"].mean()) / 2
            for ln in CARD_LINES:
                u = nb_sf(ln, card, 12.0)
                P[f"Kart {str(ln).replace('.', ',')} Üst"], P[f"Kart {str(ln).replace('.', ',')} Alt"] = u, 1 - u
        # Model belirsizliği: 1X2 ailesi için v1 ↔ v5 ayrılığı; gol ailesi için λ ±%10 duyarlılığı
        dis = 0.5 * float(np.abs(p1[i] - p5[i]).sum())
        jl, jh = joint(lh * kg * 0.9, la * kg * 0.9, f_first), joint(lh * kg * 1.1, la * kg * 1.1, f_first)
        f = f1s.loc[mid]
        stats = {"elo_ev": round(float(f.get("elo_home", np.nan)), 0), "elo_dep": round(float(f.get("elo_away", np.nan)), 0),
                 "λ_ev": round(lh, 2), "λ_dep": round(la, 2), "kalibre_toplam_λ": round((lh + la) * kg, 2), "önceki_sezon_lig_golü": round(L_prev, 2),
                 "son5_puan_ev": _pts(hh.tail(5)), "son5_puan_dep": _pts(ha.tail(5)),
                 "son10_attığı_ev": round(float(hh["attığı"].mean()), 2), "son10_yediği_ev": round(float(hh["yediği"].mean()), 2),
                 "son10_attığı_dep": round(float(ha["attığı"].mean()), 2), "son10_yediği_dep": round(float(ha["yediği"].mean()), 2),
                 "son10_2.5üst_ev": round(float(((hh["attığı"] + hh["yediği"]) > 2.5).mean()), 2),
                 "son10_2.5üst_dep": round(float(((ha["attığı"] + ha["yediği"]) > 2.5).mean()), 2),
                 "son10_kg_ev": round(float(((hh["attığı"] > 0) & (hh["yediği"] > 0)).mean()), 2),
                 "son10_kg_dep": round(float(((ha["attığı"] > 0) & (ha["yediği"] > 0)).mean()), 2),
                 "iç_saha_son5_puan_ev": _pts(hh[hh["iç_saha"]].tail(5)), "dış_saha_son5_puan_dep": _pts(ha[~ha["iç_saha"]].tail(5)),
                 "isabetli_şut_payı_ev": None if pd.isna(f.get("sot_share_home")) else round(float(f.get("sot_share_home")), 3),
                 "isabetli_şut_payı_dep": None if pd.isna(f.get("sot_share_away")) else round(float(f.get("sot_share_away")), 3),
                 "lig_maç_başı_gol(bu sezon)": round(league_goals, 2), "ilk_yarı_gol_payı(lig)": round(f_first, 3),
                 "korner_beklentisi": None if cor is None else round(float(cor), 1), "kart_beklentisi": None if card is None else round(float(card), 1),
                 "v1": [round(float(x), 3) for x in p1[i]], "v5": [round(float(x), 3) for x in p5[i]], "v1_v5_ayrılığı": round(dis, 3)}
        suff_score = min(season_n) + 2 * (hh["korner_lehte"].notna().sum() >= 8)
        suff = "yüksek" if min(season_n) >= 8 else "orta" if min(season_n) >= 4 else "düşük"
        sens = {}
        for k in range(5):
            sens[f"{k},5 Üst"] = sens[f"{k},5 Alt"] = abs(jh["üst"][f"{k}.5"] - jl["üst"][f"{k}.5"]) / 2
        sens["KG Var"] = sens["KG Yok"] = abs(jh["karşılıklı_gol"] - jl["karşılıklı_gol"]) / 2
        use_dc = validation.get("skor_modelleri", {}).get("seçilen") == "Dixon-Coles"
        sc = dixon_coles(lh, la, rho)[:7, :7] if use_dc else sk[:7, :7]
        sc = sc / sc.sum()
        h1s = h1m[:5, :5] / h1m[:5, :5].sum()
        top = np.dstack(np.unravel_index(np.argsort(-sc.ravel()), sc.shape))[0][:3]
        top1 = np.dstack(np.unravel_index(np.argsort(-h1s.ravel()), h1s.shape))[0][:3]
        out.append({"match_id": mid, "lig": league, "lig_sürümü": inc, "lig_sürüm_durumu": incumbent_status(league), "sezon": r["season"],
                    "başlama": str(r["kickoff"])[:16], "ev": r["home_team"], "deplasman": r["away_team"],
                    "veri_yeterliliği": suff, "sezon_maçı(ev,dep)": list(season_n), "_suff_score": suff_score,
                    "olasılıklar": {k: float(v) for k, v in P.items()}, "gölge": shadow, "duyarlılık": sens, "ayrılık": dis, "istatistikler": stats,
                    "skor": {"model": "Dixon-Coles" if use_dc else "Poisson",
                             "maç_sonu_ilk3": [{"skor": f"{a}-{b}", "olasılık": round(float(sc[a, b]), 3)} for a, b in top],
                             "ilk_yarı_ilk3": [{"skor": f"{a}-{b}", "olasılık": round(float(h1s[a, b]), 3)} for a, b in top1],
                             "en_olası_skor_olasılığı": round(float(sc.max()), 3)}})
    return out


def reasons_for(sel: str, m: dict, p: float, market_p: float | None) -> tuple[list, list]:
    """Gerekçe ve risk cümleleri: yalnızca bu maçın sayılarından."""
    s, ev, dep = m["istatistikler"], m["ev"], m["deplasman"]
    why, risk = [], []
    if sel in RESULT_TYPES:
        why.append(f"Güç puanı (Elo): {ev} {s['elo_ev']:.0f}, {dep} {s['elo_dep']:.0f} (fark {s['elo_ev'] - s['elo_dep']:+.0f}).")
        why.append(f"Son 5 maç puanı: {ev} {s['son5_puan_ev']}, {dep} {s['son5_puan_dep']}; {ev} iç sahada son 5'te {s['iç_saha_son5_puan_ev']}, {dep} dış sahada son 5'te {s['dış_saha_son5_puan_dep']} puan.")
        if s["isabetli_şut_payı_ev"] is not None:
            why.append(f"İsabetli şut payı (geçmiş maçlar): {ev} %{100 * s['isabetli_şut_payı_ev']:.0f}, {dep} %{100 * s['isabetli_şut_payı_dep']:.0f}.")
        why.append(f"Gol beklentisi (v5): {ev} {s['λ_ev']}, {dep} {s['λ_dep']}.")
        if s["v1_v5_ayrılığı"] >= 0.06:
            risk.append(f"Güç modeli (v1: {', '.join(f'%{100 * x:.0f}' for x in s['v1'])}) ile gol modeli (v5: {', '.join(f'%{100 * x:.0f}' for x in s['v5'])}) ayrışıyor.")
        pd_ = m["olasılıklar"]["MS X"]
        if sel in ("MS 1", "MS 2") and pd_ >= 0.25:
            risk.append(f"Beraberlik olasılığı %{100 * pd_:.0f}.")
        if sel in ("MS 1", "ÇŞ 1X") and s["dış_saha_son5_puan_dep"] >= 10:
            risk.append(f"{dep} dış sahada son 5 maçta {s['dış_saha_son5_puan_dep']} puan topladı.")
        if sel in ("MS 2", "ÇŞ X2") and s["iç_saha_son5_puan_ev"] >= 10:
            risk.append(f"{ev} iç sahada son 5 maçta {s['iç_saha_son5_puan_ev']} puan topladı.")
    elif category(sel) in ("Korner", "Kart"):
        key = "korner_beklentisi" if sel.startswith("Korner") else "kart_beklentisi"
        why.append(f"Takımların son 10 maçlık lehte/aleyhte ortalamalarından beklenen toplam: {s[key]}.")
        risk.append("Hakem ve maç gidişatı bu sayıları güçlü biçimde etkiler; hakem verisi modelde yok.")
    else:
        if sel.startswith("Ev") or sel.startswith("Dep"):
            why.append(f"Gol beklentisi (v5, geçmiş maçlardan): {ev} {s['λ_ev']}, {dep} {s['λ_dep']}.")
        else:
            why.append(f"Toplam gol beklentisi: modelde {s['λ_ev'] + s['λ_dep']:.2f}, lig ortalamasına (önceki sezon {s['önceki_sezon_lig_golü']}) doğru kalibre edilince {s['kalibre_toplam_λ']}; lig bu sezon maç başı {s['lig_maç_başı_gol(bu sezon)']}.")
        why.append(f"Son 10 maç: {ev} attığı {s['son10_attığı_ev']} / yediği {s['son10_yediği_ev']}; {dep} attığı {s['son10_attığı_dep']} / yediği {s['son10_yediği_dep']}.")
        if "Üst" in sel or "Alt" in sel:
            why.append(f"Son 10 maçta 2,5 üst biten maç oranı: {ev} %{100 * s['son10_2.5üst_ev']:.0f}, {dep} %{100 * s['son10_2.5üst_dep']:.0f}.")
        if sel.startswith("KG"):
            why.append(f"Son 10 maçta karşılıklı gol oranı: {ev} %{100 * s['son10_kg_ev']:.0f}, {dep} %{100 * s['son10_kg_dep']:.0f}.")
        if sel.startswith("İY") or sel.startswith("2Y"):
            why.append(f"Ligde gollerin %{100 * s['ilk_yarı_gol_payı(lig)']:.0f}'i ilk yarıda.")
        lo, hi = min(s["son10_attığı_ev"], s["son10_attığı_dep"]), max(s["son10_attığı_ev"], s["son10_attığı_dep"])
        if "Üst" in sel and lo < 1.0:
            risk.append(f"Takımlardan biri son 10 maçta maç başı {lo} gol attı.")
        if "Alt" in sel and hi > 1.8:
            risk.append(f"Takımlardan biri son 10 maçta maç başı {hi} gol attı.")
    if market_p is not None and abs(market_p - p) >= MAX_OPTIMISM:
        risk.append(f"Piyasa (marjı arındırılmış) %{100 * market_p:.0f} veriyor; model %{100 * p:.0f}. Piyasa geçmişte modelden isabetliydi.")
    if m["veri_yeterliliği"] != "yüksek":
        risk.append(f"Bu sezon az maç verisi: {ev} {m['sezon_maçı(ev,dep)'][0]}, {dep} {m['sezon_maçı(ev,dep)'][1]} maç.")
    if sel in RESULT_TYPES and "sınanmadı" in str(m.get("lig_sürüm_durumu", "")):
        risk.append("Bu ligde maç sonucu modeli kilitli sette sınanmadı.")
    return why, risk


def uncertainty(sel: str, m: dict, val: dict) -> tuple[float, str]:
    """Yarı genişlik (olasılık puanı): model ayrılığı/λ duyarlılığı + o türün o olasılık dilimindeki kalibrasyon sapması."""
    p = m["olasılıklar"][sel]
    u = m["duyarlılık"].get(sel, 0.0) if sel not in RESULT_TYPES else m["ayrılık"] / 2
    band = None
    for k, b in val.get("yüksek_olasılık_dilimleri", {}).items():
        lo, hi = (int(x) / 100 for x in k.strip("%").split("–"))
        if lo <= p < hi + (0.01 if hi == 1 else 0):
            band = b
    if band:
        u += abs(band["ort_olasılık"] - band["gerçekleşme"])
    u = float(u)
    return u, ("düşük" if u < 0.03 else "orta" if u < 0.06 else "yüksek")


def model_label(sel: str, m: dict) -> str:
    if sel in RESULT_TYPES:
        return m["lig_sürümü"]
    if sel.startswith(("Ev", "Dep")) or sel in ("İY 1", "İY X", "İY 2"):
        return "v5 + ortak skor dağılımı"
    if sel in GOAL_TYPES:
        return "v5g (lig ortalamasına kalibre toplam gol)"
    return "son 10 maç ortalaması + negatif binom"


MAX_OPTIMISM = 0.05  # H20: model piyasadan >5 puan iyimserken geçmiş 3 sezonun üçünde de fazla iyimserdi (≈9 puan); ana listeye ve kuponlara alınmaz
MIN_ODDS = 1.50  # makul oran: ana listede bundan düşük oranlı seçenek gösterilmez (yüksek isabet görüntüsünü yapay biçimde şişirir)


def reliability(sel: str, m: dict, v: dict, lig_ece, ul: str) -> dict:
    """Model güvenilirliği: olasılıktan AYRI bir bilgi. Doğrulama türü, ligdeki kalibrasyon ve belirsizlikten."""
    notes, score = [], 0
    if sel in RESULT_TYPES:
        st = str(m.get("lig_sürüm_durumu", ""))
        if "sınanmadı" in st:
            notes.append("Bu ligde maç sonucu modeli kilitli sette sınanmadı (yalnızca geçmiş sezon doğrulaması)."); score -= 1
        else:
            notes.append("Maç sonucu modeli bu ligde ön kayıtlı kilitli sette doğrulandı."); score += 1
    else:
        notes.append("Tür ön kayıtlı onay testinde (2025/26, 15 lig) doğrulandı." if sel in GOAL_TYPES else "Tür geçmiş sezonlarda (2022/23–2024/25) doğrulandı.")
    if lig_ece is not None:
        notes.append(f"Bu ligdeki kalibrasyon sapması (ECE) {lig_ece:.3f}."); score += 1 if lig_ece <= 0.03 else 0
    if ul == "yüksek":
        score -= 1; notes.append("Modeller arası ayrılık / kalibrasyon belirsizliği yüksek.")
    elif ul == "düşük":
        score += 1
    if m["veri_yeterliliği"] == "düşük":
        score -= 1; notes.append("Takımların bu sezon az maçı var.")
    return {"düzey": "yüksek" if score >= 2 else "orta" if score >= 0 else "düşük", "açıklama": notes}


def build_selections(matches: list, validation: dict, odds: dict, now_iso: str) -> tuple[list, list]:
    """Yayınlanan seçenekler (yalnızca doğrulanmış türler) ve doğrulanmadığı için olasılığı gösterilmeyen türler."""
    types = validation.get("türler", {})
    rows, hidden, hidden_league = [], set(), {}
    for m in matches:
        if "olasılıklar" not in m:
            continue
        o = odds.get(m["match_id"], {})
        for sel, p in m["olasılıklar"].items():
            v = types.get(sel)
            lig_ece = (v or {}).get("lig_ECE", {}).get(m["match_id"].split("-")[0])
            if not v or v.get("durum") != "doğrulandı":
                hidden.add(sel)
                continue
            if lig_ece is not None and lig_ece > 0.05:
                hidden_league.setdefault(sel, set()).add(m["lig"])
                continue
            mo = o.get(sel)
            mp = o.get("_p", {}).get(sel)
            why, risk = reasons_for(sel, m, p, mp)
            u, ul = uncertainty(sel, m, v)
            rel = reliability(sel, m, v, lig_ece, ul)
            optimistic = mp is not None and p - mp > MAX_OPTIMISM
            main = bool(mo) and mo >= MIN_ODDS and not optimistic
            rows.append({"match_id": m["match_id"], "lig": m["lig"], "başlama": m["başlama"], "başlama_utc": m.get("başlama_utc"), "ev": m["ev"], "deplasman": m["deplasman"],
                         "ana_liste": main, "ana_liste_dışı_nedeni": None if main else ("piyasa oranı yok" if not mo else f"oran {mo:.2f} < {MIN_ODDS:.2f} (çok düşük)" if mo < MIN_ODDS
                                                                       else f"model piyasadan {100 * (p - mp):.0f} puan iyimser (H20: bu durumda genellikle piyasa haklı)"),
                         "model_güvenilirliği": rel, "oran_zamanı": o.get("_zaman") if mo else None,
                         "seçenek": sel, "tür": category(sel), "olasılık": round(p, 4), "piyasa_oranı": mo, "piyasa_olasılığı": None if mp is None else round(mp, 4),
                         "oran_kaynağı": o.get("_kaynak") if mo else None, "gerekçeler": why, "riskler": risk,
                         "belirsizlik": round(u, 3), "belirsizlik_düzeyi": ul, "veri_yeterliliği": m["veri_yeterliliği"],
                         "model": model_label(sel, m),
                         "lig_sürüm_durumu": m["lig_sürüm_durumu"], "güncellendi": now_iso})
    rows.sort(key=lambda r: -r["olasılık"])
    return rows, {"doğrulanmayan_türler": sorted(hidden),
                  "ligde_kalibrasyonu_zayıf(ECE>0.05)": {k: sorted(v) for k, v in sorted(hidden_league.items())}}


COUPON_CATEGORIES = (  # yaklaşık hedefler: katı sınır değil, kabul aralığı
    {"ad": "3 oran civarı", "hedef": 3.0, "aralık": (2.6, 3.8)},
    {"ad": "5 oran civarı", "hedef": 5.0, "aralık": (4.2, 6.5)},
    {"ad": "15 oran ve üzeri", "hedef": 15.0, "aralık": (12.5, 30.0)},
)
# Aynı gün oynanan maçların sonuçları arasındaki ölçülen bağımlılık (research/coupon_dependence.py, 42.547 maç, geliştirme verisi).
DEPENDENCE = {"aynı_lig": {"MS": (-0.0045, 0.0061), "gol": (-0.0092, 0.0009)}, "farklı_lig": {"MS": (-0.0027, 0.0007), "gol": (-0.0001, 0.003)}}


def joint_with_dependence(legs: list, rho_pick) -> float:
    """İkili düzeltme: P ≈ Πp · Π_{i<j}(1 + ρ_ij·√((1−p_i)(1−p_j)/(p_i p_j))). ρ=0 bağımsızlıktır."""
    ps = [l["olasılık"] for l in legs]
    out = float(np.prod(ps))
    for i in range(len(legs)):
        for j in range(i + 1, len(legs)):
            rho = rho_pick(legs[i], legs[j])
            out *= max(0.0, 1 + rho * np.sqrt((1 - ps[i]) * (1 - ps[j]) / (ps[i] * ps[j])))
    return out


def _dep_range(a: dict, b: dict, which: int) -> float:
    same = "aynı_lig" if a["lig"] == b["lig"] and str(a["başlama"])[:10] == str(b["başlama"])[:10] else "farklı_lig"
    kind = "MS" if a["seçenek"].startswith("MS") and b["seçenek"].startswith("MS") else "gol"
    return DEPENDENCE[same][kind][which]


def coupons(selections: list, categories=COUPON_CATEGORIES, pool: int = 80, max_legs: int = 8, max_gap: float = MAX_OPTIMISM,
            min_odds: float = MIN_ODDS, max_per_league: int = 2, min_legs: int = 2, history: dict | None = None, fixed: dict | None = None) -> list:
    """Parasız simülasyon kombinasyonları.
    * Yalnızca GERÇEK piyasa oranı olan, oranı ≥ min_odds, doğrulanmış, verisi yeterli, belirsizliği yüksek olmayan ve
      model–piyasa farkı ≤ max_gap olan seçenekler.
    * Bir karşılaşma TÜM kuponlarda en fazla bir kez kullanılır (aynı maçın başka sonuç türü de tekrar sayılır).
    * En az iki ayak; hedef aralıktaki kombinasyonlar arasından model birleşik olasılığı en yüksek olan seçilir. Her ek ayak olasılığı
      düşürdüğünden ve oranı 1,30'dan düşük ayak kabul edilmediğinden, yalnızca oranı doldurmak için eklenen gereksiz ayak seçilmez
      (bir ayak çıkarıldığında hâlâ aralıkta kalan kombinasyon daha olasıdır ve onun yerine o seçilir).
    * Kombinasyon kurulamazsa üretilmez; kategori sayısını doldurmak için zorlanmaz."""
    cand = [s for s in selections if s.get("piyasa_oranı") and s["piyasa_oranı"] >= min_odds and s["veri_yeterliliği"] != "düşük"
            and (s.get("model_güvenilirliği") or {}).get("düzey") != "düşük"
            and s["belirsizlik_düzeyi"] != "yüksek" and s.get("piyasa_olasılığı") is not None and abs(s["olasılık"] - s["piyasa_olasılığı"]) <= max_gap]
    cand = sorted(cand, key=lambda s: -s["olasılık"])[:pool]
    fixed = fixed or {}
    # Bugün daha önce kaydedilmiş kuponlar değişmez: aynen gösterilir ve maçları diğer kategorilerde kullanılmaz.
    used_matches: set = {l["match_id"] for c in fixed.values() for l in c["ayaklar"]}
    out = []
    for cat in categories:
        if cat["ad"] in fixed:
            out.append({**fixed[cat["ad"]], "geçmiş": (history or {}).get(cat["ad"]), "sabit": True})
            continue
        lo_t, hi_t = cat["aralık"]
        avail = [c for c in cand if c["match_id"] not in used_matches]
        beams, best = [((), 1.0, 1.0)], None
        for n_legs in range(1, max_legs + 1):
            nxt = []
            for legs, po, pp in beams:
                used = {avail[i]["match_id"] for i in legs}
                lg = [avail[i]["lig"] for i in legs]
                start = legs[-1] + 1 if legs else 0
                for i in range(start, len(avail)):
                    c = avail[i]
                    if c["match_id"] in used or lg.count(c["lig"]) >= max_per_league:
                        continue
                    nl, no, np_ = legs + (i,), po * c["piyasa_oranı"], pp * c["olasılık"]
                    if n_legs >= min_legs and lo_t <= no <= hi_t and (best is None or np_ > best[2]):
                        best = (nl, no, np_)
                    if no < hi_t:
                        nxt.append((nl, no, np_))
            beams = sorted(nxt, key=lambda b: -(b[2] * b[1] ** 0.5))[:400]
            if not beams:
                break
        hist = (history or {}).get(cat["ad"])
        if best is None:
            out.append({"kategori": cat["ad"], "hedef_oran": cat["hedef"], "durum": "üretilemedi", "geçmiş": hist,
                        "neden": f"Uygun seçeneklerle (gerçek oran ≥ {min_odds:.2f}, doğrulanmış tür, yeterli veri, model–piyasa farkı ≤ {int(max_gap * 100)} puan, "
                                 f"başka kuponda kullanılmamış maç) {lo_t:g}–{hi_t:g} oran aralığına ulaşılamadı."})
            continue
        legs = [avail[i] for i in best[0]]
        used_matches |= {l["match_id"] for l in legs}
        unc = [l["belirsizlik"] for l in legs]
        p_dep_lo = joint_with_dependence(legs, lambda a, b: _dep_range(a, b, 0))
        p_dep_hi = joint_with_dependence(legs, lambda a, b: _dep_range(a, b, 1))
        lo = float(np.prod([max(l["olasılık"] - u, 0.0) for l, u in zip(legs, unc)]))
        hi = float(np.prod([min(l["olasılık"] + u, 1.0) for l, u in zip(legs, unc)]))
        imp = float(np.prod([l["piyasa_olasılığı"] for l in legs]))
        same = {}
        for l in legs:
            same.setdefault((l["lig"], str(l["başlama"])[:10]), []).append(f"{l['ev']} – {l['deplasman']}")
        dep = ["Her ayak farklı bir karşılaşmadan; aynı maçın iki sonucu birlikte kullanılmadı.",
               f"Aynı gün oynanan maçlar arasındaki sonuç bağımlılığı geçmiş veride ölçüldü (42.547 maç): korelasyon |ρ| < 0,01. "
               f"Bu belirsizlik birleşik olasılığa %{100 * min(p_dep_lo, p_dep_hi):.2f}–%{100 * max(p_dep_lo, p_dep_hi):.2f} aralığı olarak yansıyor."]
        dep += [f"{lg} ({d}): {', '.join(v)} aynı gün aynı ligde." for (lg, d), v in same.items() if len(v) > 1]
        why = [f"{len(legs)} ayak, toplam oran {best[1]:.2f}: {lo_t:g}–{hi_t:g} aralığındaki kombinasyonlar içinde model olasılığı en yüksek olan.",
               f"Model birleşik olasılığı %{100 * best[2]:.1f}; piyasa oranlarından çıkan (marjı arındırılmış) %{100 * imp:.1f}."]
        risk = [f"{l['ev']} – {l['deplasman']} ({l['seçenek']}): " + (l["riskler"][0] if l.get("riskler") else "belirgin ek risk saptanmadı; yine de olasılık %" + f"{100 * l['olasılık']:.0f}")
                for l in legs]
        out.append({"kategori": cat["ad"], "hedef_oran": cat["hedef"], "durum": "üretildi", "toplam_oran": round(best[1], 2), "birleşik_olasılık": round(best[2], 4),
                    "bağımlılık_düzeltmeli_olasılık": round((p_dep_lo + p_dep_hi) / 2, 4),
                    "olasılık_aralığı": [round(lo, 4), round(hi, 4)], "piyasaya_göre_birleşik_olasılık": round(imp, 4),
                    "bağımlılıklar": dep, "gerekçeler": why, "riskler": risk, "geçmiş": hist,
                    "ayaklar": [{k: l.get(k) for k in ("match_id", "lig", "başlama", "başlama_utc", "ev", "deplasman", "seçenek", "olasılık", "piyasa_oranı", "piyasa_olasılığı", "belirsizlik", "oran_zamanı")} for l in legs]})
    return out


def score_picks(matches: list, n_max: int = 5) -> list:
    """Günün skor tahminleri: yeterli veri, düşük model ayrılığı ve belirgin en olası skor. En fazla n_max maç."""
    ok = [m for m in matches if "skor" in m and m["veri_yeterliliği"] == "yüksek" and m["ayrılık"] < 0.06]
    ok.sort(key=lambda m: -m["skor"]["en_olası_skor_olasılığı"])
    out = []
    for m in ok[:n_max]:
        s = m["istatistikler"]
        out.append({"match_id": m["match_id"], "lig": m["lig"], "başlama": m["başlama"], "ev": m["ev"], "deplasman": m["deplasman"],
                    **m["skor"],
                    "gerekçeler": [f"Gol beklentisi {m['ev']} {s['λ_ev']}, {m['deplasman']} {s['λ_dep']}.",
                                   f"Son 10 maç: {m['ev']} {s['son10_attığı_ev']}–{s['son10_yediği_ev']}, {m['deplasman']} {s['son10_attığı_dep']}–{s['son10_yediği_dep']} (attığı–yediği ortalama).",
                                   f"v1 ↔ v5 ayrılığı {s['v1_v5_ayrılığı']} (düşük = modeller uyumlu)."],
                    "belirsizlik": f"En olası skor bile yalnızca %{100 * m['skor']['en_olası_skor_olasılığı']:.0f} olasılıklı; ilk üç skor birlikte %{100 * sum(x['olasılık'] for x in m['skor']['maç_sonu_ilk3']):.0f}."})
    return out


def settle(sel: str, r) -> int | None:
    """Gerçekleşen sonuçla seçenek değerlendirmesi (1 tuttu, 0 tutmadı, None veri yok)."""
    hg, ag = r.get("home_goals"), r.get("away_goals")
    if pd.isna(hg) or pd.isna(ag):
        return None
    hg, ag = int(hg), int(ag)
    h1, a1 = r.get("ht_home_goals"), r.get("ht_away_goals")
    t = hg + ag
    simple = {"MS 1": hg > ag, "MS X": hg == ag, "MS 2": hg < ag, "ÇŞ 1X": hg >= ag, "ÇŞ 12": hg != ag, "ÇŞ X2": hg <= ag,
              "KG Var": hg > 0 and ag > 0, "KG Yok": not (hg > 0 and ag > 0)}
    if sel in simple:
        return int(simple[sel])
    if sel[0].isdigit():
        k = int(sel[0])
        return int(t > k) if "Üst" in sel else int(t <= k)
    if sel.startswith("Ev ") or sel.startswith("Dep "):
        k = int(sel.split()[1][0])
        return int((hg if sel.startswith("Ev") else ag) > k)
    if sel.startswith("İY") or sel.startswith("2Y"):
        if pd.isna(h1) or pd.isna(a1):
            return None
        h1, a1 = int(h1), int(a1)
        if sel in ("İY 1", "İY X", "İY 2"):
            return int({"İY 1": h1 > a1, "İY X": h1 == a1, "İY 2": h1 < a1}[sel])
        k = int(sel.split()[1][0])
        return int((h1 + a1 if sel.startswith("İY") else t - h1 - a1) > k)
    for name, hc, ac in (("Korner", "home_corners", "away_corners"), ("Kart", "home_yellow", "away_yellow")):
        if sel.startswith(name):
            a, b = r.get(hc), r.get(ac)
            if pd.isna(a) or pd.isna(b):
                return None
            ln = float(sel.split()[1].replace(",", "."))
            return int((a + b) > ln) if "Üst" in sel else int((a + b) <= ln)
    return None


def pick_best_per_match(selections: list) -> list:
    return list({s["match_id"]: s for s in sorted(selections, key=lambda s: s["olasılık"])}.values())


def market_odds_from_fixtures(fx: pd.DataFrame, ids_by_key: dict, odds_time: str | None = None) -> dict:
    """fixtures.csv'deki piyasa ORTALAMASI oranları (AvgH/AvgD/AvgA, Avg>2.5/Avg<2.5). Olasılıklar marj arındırılmış."""
    out = {}
    for _, r in fx.iterrows():
        key = (r.get("Div"), str(r.get("HomeTeam")), str(r.get("AwayTeam")))
        mid = ids_by_key.get(key)
        if mid is None:
            continue
        src, t = r.get("_OddsSource"), r.get("_OddsTime")
        if isinstance(src, str) and src:
            o = {"_kaynak": src, "_p": {}, "_zaman": t if isinstance(t, str) else None}
        else:
            o = {"_kaynak": "football-data.co.uk fixtures.csv, piyasa ortalaması (Avg)", "_p": {}, "_zaman": odds_time}
        h, d, a = (pd.to_numeric(r.get(c), errors="coerce") for c in ("AvgH", "AvgD", "AvgA"))
        if all(np.isfinite([h, d, a])) and min(h, d, a) > 1:
            inv = np.array([1 / h, 1 / d, 1 / a])
            pn = inv / inv.sum()
            o.update({"MS 1": float(h), "MS X": float(d), "MS 2": float(a)})
            o["_p"].update({"MS 1": float(pn[0]), "MS X": float(pn[1]), "MS 2": float(pn[2]),
                            "ÇŞ 1X": float(pn[0] + pn[1]), "ÇŞ 12": float(pn[0] + pn[2]), "ÇŞ X2": float(pn[1] + pn[2])})
        ov, un = (pd.to_numeric(r.get(c), errors="coerce") for c in ("Avg>2.5", "Avg<2.5"))
        if all(np.isfinite([ov, un])) and min(ov, un) > 1:
            inv = np.array([1 / ov, 1 / un])
            pn = inv / inv.sum()
            o.update({"2,5 Üst": float(ov), "2,5 Alt": float(un)})
            o["_p"].update({"2,5 Üst": float(pn[0]), "2,5 Alt": float(pn[1])})
        out[mid] = o
    return out


__all__ = ["league_matches", "build_selections", "coupons", "score_picks", "settle", "market_odds_from_fixtures", "category", "combinations"]
