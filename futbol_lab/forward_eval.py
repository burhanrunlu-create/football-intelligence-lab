"""İleriye dönük (kör) tahmin günlüğünün değerlendirilmesi.

Yalnızca maçtan ÖNCE kaydedilmiş ilk tahminler puanlanır. Ölçüler: RPS, Brier, log-loss,
1X2 isabeti ve kalibrasyon; kırılımlar: lig, takım, model, sürüm durumu (sınanmış/sınanmamış),
favori gücü. Fikstür kaynağında görünmediği için hiç tahmin edilmeyen maçlar ayrıca raporlanır.
Bu izleme betimleyicidir: biçimsel karar yalnızca ön kayıtlı ara noktada verilir.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .model import log_loss, rps
from .schema import outcome


def pair_key(df: pd.DataFrame) -> pd.Series:
    """Ertelenen maçta tarih değişebilir; eşleşme sezon + ev + deplasman ile yapılır."""
    return df["season"].astype(str) + "|" + df["home_team"].astype(str) + "|" + df["away_team"].astype(str)


def _metrics(p: np.ndarray, y: np.ndarray) -> dict:
    return {"maç": int(len(y)),
            "rps": round(float(rps(p, y).mean()), 5),
            "brier": round(float(((p - np.eye(3)[y]) ** 2).sum(1).mean()), 5),
            "log_loss": round(float(log_loss(p, y).mean()), 5),
            "isabet_1x2": round(float((p.argmax(1) == y).mean()), 3)}


def _calibration(p: np.ndarray, y: np.ndarray, edges=(0, .2, .35, .5, .65, 1.0001)) -> list:
    """Tüm (maç, sonuç) olasılıkları dilimlenir: tahmin edilen ortalama vs gerçekleşme sıklığı."""
    q = p.ravel()
    hit = (np.eye(3)[y]).ravel()
    rows = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (q >= lo) & (q < hi)
        if m.any():
            rows.append({"aralık": f"{lo:.2f}–{min(hi, 1):.2f}", "tahmin": round(float(q[m].mean()), 3),
                         "gerçekleşme": round(float(hit[m].mean()), 3), "n": int(m.sum())})
    return rows


def evaluate(log: pd.DataFrame, results: pd.DataFrame, status_of=None, min_team: int = 3) -> dict:
    """log: tahmin günlüğü; results: aynı ligin sonuç verisi (match_status, skorlar)."""
    out = {"günlükteki_tahmin": int(len(log)), "sonuçlanan": 0}
    if not len(log):
        return out
    played = results[results["match_status"] == "oynandı"].copy()
    played["key"] = pair_key(played)
    res = played.drop_duplicates("key").set_index("key")
    lg = log.copy()
    lg["key"] = pair_key(lg)
    hükmen = results[results["match_status"] == "hükmen"]
    out["hükmen_nedeniyle_puanlanmayan"] = int(lg["key"].isin(set(pair_key(hükmen))).sum())
    lg = lg[lg["key"].isin(res.index)].copy()
    if not len(lg):
        return out
    y = outcome(res.loc[lg["key"], "home_goals"], res.loc[lg["key"], "away_goals"])
    p = lg[["p_home", "p_draw", "p_away"]].to_numpy(dtype=float)
    out["sonuçlanan"] = int(len(lg))
    out.update(_metrics(p, y))
    out["model_rps"] = out["rps"]
    out["kalibrasyon"] = _calibration(p, y)
    o = lg[["odds_home", "odds_draw", "odds_away"]].to_numpy(dtype=float)
    ok = np.isfinite(o).all(1)
    if ok.any():
        inv = 1 / o[ok]
        pm = inv / inv.sum(1, keepdims=True)
        out["oranlı_maç"] = int(ok.sum())
        out["piyasa_rps_aynı_maçlar"] = round(float(rps(pm, y[ok]).mean()), 5)
        out["model_rps_aynı_maçlar"] = round(float(rps(p[ok], y[ok]).mean()), 5)
    lg["y"] = y
    lg["rps"] = rps(p, y)
    lg["favori_gücü"] = pd.cut(p.max(1), [0, .45, .6, 1.01], labels=["dengeli (<%45)", "orta (%45–60)", "net favori (≥%60)"])
    if status_of is not None and "model_status" not in lg.columns:
        lg["model_status"] = lg.get("league", pd.Series("", index=lg.index)).map(status_of)
    kır = {}
    for col in ["model", "model_status", "favori_gücü", "league"]:
        if col in lg.columns and lg[col].notna().any():
            kır[col] = {str(k): _metrics(g[["p_home", "p_draw", "p_away"]].to_numpy(float), g["y"].to_numpy())
                        for k, g in lg.groupby(col, observed=True)}
    teams = pd.concat([lg.assign(takım=lg["home_team"]), lg.assign(takım=lg["away_team"])])
    tm = teams.groupby("takım")["rps"].agg(["mean", "count"])
    tm = tm[tm["count"] >= min_team].sort_values("mean")
    kır["takım (en az %d maç)" % min_team] = {t: {"maç": int(v["count"]), "rps": round(float(v["mean"]), 4)} for t, v in tm.iterrows()}
    out["kırılımlar"] = kır
    fav = p.argmax(1)
    out["başarısızlık_türleri"] = {
        "favori_kaybetti": int(((p.max(1) >= 0.55) & (fav != 1) & (y == 2 - fav)).sum()),
        "beraberlik_kaçtı": int(((y == 1) & (p[:, 1] < 0.25)).sum()),
        "sürpriz_sonuç(<%20)": int((p[np.arange(len(y)), y] < 0.2).sum()),
    }
    return out


def missed(log: pd.DataFrame, results: pd.DataFrame, since: pd.Timestamp) -> dict:
    """Günlük başladıktan sonra oynanan ama hiç tahmini kaydedilmemiş maçlar (fikstür kaynağında
    zamanında görünmedi ya da tahmin anında geçmişteydi)."""
    played = results[(results["match_status"] == "oynandı")].copy()
    k = pd.to_datetime(played["kickoff"], utc=True)
    played = played[k.dt.floor("D") > since.floor("D")]
    keys = set(pair_key(log)) if len(log) else set()
    miss = played[~pair_key(played).isin(keys)]
    return {"başlangıçtan_sonra_oynanan": int(len(played)), "kaçırılan": int(len(miss)),
            "kapsama": round(1 - len(miss) / len(played), 3) if len(played) else None,
            "örnekler": [f"{str(r.kickoff)[:10]} {r.home_team}–{r.away_team}" for r in miss.tail(10).itertuples()]}
