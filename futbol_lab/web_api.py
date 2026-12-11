"""Tarayıcı (Pyodide) ve komut satırı için JSON döndüren giriş noktaları."""
from __future__ import annotations

import io
import json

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
