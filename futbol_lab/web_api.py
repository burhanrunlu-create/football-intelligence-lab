"""Tarayıcı (Pyodide) ve komut satırı için JSON döndüren giriş noktaları."""
from __future__ import annotations

import io
import json

import numpy as np
import pandas as pd

from . import pipeline, synthetic
from .evaluation import LockboxRegistry
from .gate import PredictionBlocked


def demo_csv() -> str:
    return synthetic.generate().to_csv(index=False)


def _clean(obj):
    return json.loads(json.dumps(obj, ensure_ascii=False, default=str))


def prepare_input(texts_json: str) -> str:
    """Tarayıcıdan gelen dosya metinlerini (JSON liste) proje şemasında tek CSV'ye çevirir.
    football-data.co.uk dosyaları otomatik tanınır; diğerleri proje şemasında kabul edilir."""
    from .sources import football_data as fd

    texts = json.loads(texts_json)
    fd_texts = [t for t in texts if fd.is_football_data(t)]
    own = [pd.read_csv(io.StringIO(t)) for t in texts if not fd.is_football_data(t)]
    parts = own + ([fd.convert_auto(fd_texts)] if fd_texts else [])
    return pd.concat(parts, ignore_index=True).to_csv(index=False)


def run_check(csv_text: str, as_of: str = "", min_score: float = 50.0) -> str:
    df = pd.read_csv(io.StringIO(csv_text))
    as_of_ts = pd.Timestamp(as_of, tz="UTC") if as_of else None
    out: dict = {}
    try:
        r = pipeline.predict_upcoming(df, as_of=as_of_ts, min_score=min_score)
        c = r["check"]
        out["tahminler"] = r["predictions"].astype({"kickoff": str}).to_dict("records") if len(r["predictions"]) else []
    except PredictionBlocked:
        c = pipeline.check(df, as_of=as_of_ts, min_score=min_score)
        out["tahminler"] = None
    out["doğrulama"] = c["report"].to_dict()
    out["analiz_edilebilirlik"] = c["score"]
    out["kapı"] = c["gate"].to_dict()
    return json.dumps(_clean(out), ensure_ascii=False)


def run_experiments(csv_text: str, registry_json: str = "{}", margin: float = 0.002) -> str:
    """registry_json: tarayıcıda saklanan kilitli set defteri. Aynı veriyle
    deney tekrar çalıştırılırsa aynı kilitli setler zaten açılmış olduğu için
    reddedilir; bu bilinçli bir davranıştır."""
    df = pd.read_csv(io.StringIO(csv_text))
    reg = LockboxRegistry()
    reg.entries = json.loads(registry_json or "{}")
    out: dict = {}
    try:
        out["sürüm_deneyi"] = pipeline.version_experiment(df, registry=reg, margin=margin)
    except Exception as e:  # noqa: BLE001 — kullanıcıya gösterilecek
        out["sürüm_deneyi_hatası"] = str(e)
    out["anomali_deneyi"] = pipeline.anomaly_experiment(df)
    out["defter"] = reg.entries
    return json.dumps(_clean(out), ensure_ascii=False)


DYN_LABELS = {
    "elo_diff": "Güç farkı (Elo, ev avantajı dahil)",
    "sot_share": "Son 10 maç isabetli şut payı",
    "finish_luck": "Son 10 maç bitiricilik şansı (gol − beklenen)",
    "pts_5": "Son 5 maç puan ortalaması",
    "gd_5": "Son 5 maç averaj ortalaması",
    "pts_20": "Son 20 maç puan ortalaması",
    "adj_10": "Son 10 maç rakibe göre düzeltilmiş averaj",
    "venue_pts": "Son 5 iç saha / deplasman maçı puan ortalaması",
    "half2_bias": "İkinci yarı eğilimi (son 10 maç)",
    "rest": "Dinlenme (gün, 14 ile sınırlı)",
    "load14": "Son 14 günde maç",
    "rank": "Sıralama (1 = lider, oran)",
    "relegation_fight": "Düşme mücadelesi",
    "title_race": "Şampiyonluk yarışı",
    "aimless": "Hedefsiz (sezon sonu)",
}


def upcoming_matches(csv_text: str) -> str:
    df = pd.read_csv(io.StringIO(csv_text))
    up = df[df["home_goals"].isna() | df["away_goals"].isna()].sort_values("kickoff")
    return json.dumps([{"match_id": r.match_id, "label": f"{str(r.kickoff)[:16]} · {r.league} · {r.home_team} – {r.away_team}"}
                       for r in up.itertuples()][:300], ensure_ascii=False)


def analyze_match(csv_text: str, match_id: str, live_json: str = "{}") -> str:
    """Tek maç analizi: sürüm olasılıkları, görüş ayrılığı, dinamik özellikler, benzer geçmiş maçlar, canlı model girdisi.
    Kritik veri hatası varsa (Z4) analiz yapılmaz."""
    import numpy as np

    from .features import is_played
    from .schema import normalize
    from .similarity import outcome_distribution, similar
    from .versions import VERSIONS, incumbent_for, incumbent_status

    df = normalize(pd.read_csv(io.StringIO(csv_text)))
    if match_id not in set(df["match_id"]):
        return json.dumps({"hata": "Maç bulunamadı"}, ensure_ascii=False)
    tgt = df[df["match_id"] == match_id].iloc[0]
    c = pipeline.check(df)
    if not c["gate"].allowed:
        return json.dumps(_clean({"engellendi": c["gate"].to_dict()}), ensure_ascii=False)
    league_df = df[df["league"] == tgt["league"]]
    hist_ids = league_df.loc[is_played(league_df) & (league_df["kickoff"] < tgt["kickoff"].floor("D")), "match_id"].tolist()
    out = {"maç": {"lig": tgt["league"], "sezon": tgt["season"], "başlama": str(tgt["kickoff"])[:16],
                   "ev": tgt["home_team"], "deplasman": tgt["away_team"]},
           "yürürlükteki_sürüm": incumbent_for(tgt["league"]), "sürüm_durumu": incumbent_status(tgt["league"]), "sürümler": {}}
    feats_v1s = None
    for name in ["v1", "v5", "v6", "v8"]:
        v = VERSIONS[name]
        try:
            f = v.featurize(league_df, [match_id])
            if name == "v8":
                feats_v1s = f
            v.fit(f, hist_ids)
            p = v.predict(f, [match_id])[0]
            out["sürümler"][name] = {"ev": round(float(p[0]), 3), "beraberlik": round(float(p[1]), 3), "deplasman": round(float(p[2]), 3),
                                    "tanım": getattr(v, "description", "")}
            if name == "v5":
                out["lambda"] = {"ev": round(float(f.loc[match_id, "lambda_home"]), 3), "deplasman": round(float(f.loc[match_id, "lambda_away"]), 3)}
        except Exception as e:  # noqa: BLE001
            out["sürümler"][name] = {"hata": str(e)}
    if "lambda" in out:
        out["sonuç_dağılımları"] = market_summary(out["lambda"]["ev"], out["lambda"]["deplasman"])
    s = out["sürümler"]
    if "ev" in s.get("v1", {}) and "ev" in s.get("v5", {}):
        a = np.array([s["v1"][k] for k in ("ev", "beraberlik", "deplasman")])
        b = np.array([s["v5"][k] for k in ("ev", "beraberlik", "deplasman")])
        out["görüş_ayrılığı"] = round(float(0.5 * np.abs(a - b).sum()), 3)
    if feats_v1s is not None:
        row = feats_v1s.loc[match_id]
        dyn = []
        for k, lab in DYN_LABELS.items():
            if k == "elo_diff":
                dyn.append({"özellik": lab, "ev": round(float(row["elo_home"]), 0), "deplasman": round(float(row["elo_away"]), 0), "fark": round(float(row["elo_diff"]), 1)})
            elif f"{k}_home" in row.index:
                h, a_ = row[f"{k}_home"], row[f"{k}_away"]
                dyn.append({"özellik": lab, "ev": None if pd.isna(h) else round(float(h), 3), "deplasman": None if pd.isna(a_) else round(float(a_), 3),
                            "fark": None if pd.isna(h) or pd.isna(a_) else round(float(h - a_), 3)})
        out["özellikler"] = dyn
        out["özellik_notu"] = "Tüm değerler yalnızca bu maçtan önce sonucu bilinen maçlardan hesaplandı. Her biri sınanması gereken bir hipotezin girdisidir."
        hist = feats_v1s.loc[feats_v1s.index.isin(hist_ids)].reset_index()
        t = feats_v1s.loc[match_id].copy()
        t["kickoff"] = tgt["kickoff"]
        sim = similar(hist, t, k=100)
        dist = outcome_distribution(sim)
        out["benzer_maçlar"] = {"dağılım(100 maç)": {"ev": round(float(dist[0]), 3), "beraberlik": round(float(dist[1]), 3), "deplasman": round(float(dist[2]), 3)},
                                "en_yakın": [{"tarih": str(r.kickoff)[:10], "maç": f"{r.home_team} – {r.away_team}",
                                              "skor": f"{int(r.home_goals)}-{int(r.away_goals)}", "güç_farkı": round(float(r.elo_diff), 0),
                                              "uzaklık": round(float(r.distance), 2)} for r in sim.head(12).itertuples()],
                                "not": "Benzer maçlar tahmin olarak v6'dan zayıf çıktı (model teşhisi); burada açıklama amaçlı gösterilir."}
    return json.dumps(_clean(out), ensure_ascii=False)


def live_probabilities(lam_h: float, lam_a: float, minute: float, gh: int, ga: int, rh: int, ra: int, mult_json: str = "{}") -> str:
    """Canlı model (StatsBomb 2015/16 eğitim yarısından öğrenilen çarpanlarla)."""
    from .inplay import LiveModel

    m = LiveModel()
    mult = json.loads(mult_json or "{}")
    if mult.get("durum_çarpanı"):
        m.state_mult = {int(k): v for k, v in mult["durum_çarpanı"].items()}
        m.red_mult = {int(k): v for k, v in mult["sayısal_üstünlük_çarpanı"].items()}
    if mult.get("yoğunluk"):
        import numpy as np
        m.intensity = np.array(mult["yoğunluk"], dtype=float)
    else:
        m.uniform_time = True
    p = m.predict(lam_h, lam_a, minute, (gh, ga), (rh, ra))
    return json.dumps({"ev": round(float(p[0]), 3), "beraberlik": round(float(p[1]), 3), "deplasman": round(float(p[2]), 3)})


def market_summary(lam_h: float, lam_a: float) -> dict:
    """1X2 dışı hedefler: tek bir ortak skor dağılımından türetildiği için birbirleriyle tutarlıdır (v5 λ'ları)."""
    from .markets import joint, next_goal, consistency_errors

    j = joint(lam_h, lam_a)
    r3 = lambda v: [round(float(x), 3) for x in v]  # noqa: E731
    sk = j["skor"]
    top = sorted(((float(sk[i, k]), f"{i}-{k}") for i in range(6) for k in range(6)), reverse=True)[:8]
    err = consistency_errors(j)
    return {"kaynak": "v5 Poisson λ (ev {:.2f}, dep {:.2f}); ilk yarı gol payı 0.44".format(lam_h, lam_a),
            "ilk_yarı_1X2": r3(j["ilk_yarı"]), "ikinci_yarı_1X2": r3(j["ikinci_yarı"]), "maç_sonu_1X2(v5)": r3(j["maç_sonu"]),
            "toplam_gol_üst": {k: round(v, 3) for k, v in j["üst"].items()}, "karşılıklı_gol": round(j["karşılıklı_gol"], 3),
            "en_olası_skorlar": [{"skor": s_, "olasılık": round(p_, 3)} for p_, s_ in top],
            "ilk_golü_atan(ev/dep/yok)": r3(next_goal(lam_h, lam_a, 0.0)),
            "tutarlılık_hatası_maks": float(max(abs(v) for v in err.values())),
            "not": "Ayrı araştırma hedefleri: ilk/ikinci yarı ve skor dağılımı geliştirme verisinde sabit tabandan iyi; karşılıklı gol tabandan ayırt edilemedi; kart modeli lig ortalamasından kötü (gösterilmiyor)."}


def live_similar(bank_json: str, minute: float, gh: int, ga: int, rh: int, ra: int, xg_h: float, xg_a: float, lam_h: float, lam_a: float) -> str:
    """Canlı duruma benzeyen tarihsel durumlar (StatsBomb olay verisi)."""
    from .similarity import similar_states

    b = json.loads(bank_json)
    bank = np.array(b["satırlar"], float)
    t = [minute, int(np.clip(gh - ga, -3, 3)), int(np.clip(rh - ra, -1, 1)), xg_h - xg_a, float(np.log(max(lam_h, 0.05) / max(lam_a, 0.05)))]
    r = similar_states(bank, t, k=200)
    r["kaynak"] = b.get("kaynak")
    r["not"] = (r.get("not") or "") + " Yeniden oynatma testinde benzer durumlar canlı modelden zayıf çıktı; açıklama amaçlıdır."
    return json.dumps(_clean(r), ensure_ascii=False)
