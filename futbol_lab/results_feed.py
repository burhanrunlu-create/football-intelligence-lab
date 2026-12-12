"""Kesinleşmiş sonuçların birden çok izinli kaynaktan toplanması ve tahminlerle eşleştirilmesi.

* Tahmin dosyaları ile sonuç verileri ayrı tutulur: bu modül tahmin üretmez, yalnızca (lig, gün, ev, deplasman) → skor verir.
* Her sonuç kaynağı ve alınma zamanıyla gelir. Kaynaklar arası farklı skor → "çelişkili": değerlendirmeye girmez.
* Takım adları kaynaklar arasında farklıdır ("Arsenal FC" / "Arsenal"); aynı gün + aynı lig içinde ad benzerliğiyle
  eşleştirilir ve eşleşme yalnızca tek ve yeterince güçlü aday varsa kabul edilir.
"""
from __future__ import annotations

import json
import re
import unicodedata
import urllib.request

ALIAS = {"man": "manchester", "utd": "united", "nott'm": "nottingham", "nottm": "nottingham", "spurs": "tottenham", "wolves": "wolverhampton",
         "sp": "sporting", "ath": "athletic", "m'gladbach": "monchengladbach", "gladbach": "monchengladbach", "ein": "eintracht", "qpr": "queens park rangers"}
STOP = {"fc", "cf", "afc", "sc", "ac", "as", "ss", "us", "sv", "fk", "sk", "club", "de", "the", "cd", "ud", "rc", "rcd", "ca", "vfb", "vfl", "tsg", "1.", "calcio", "sad"}


def norm(name: str) -> list:
    s = unicodedata.normalize("NFD", str(name or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    toks = []
    for t in re.sub(r"[^a-z0-9' ]", " ", s).split():
        t = ALIAS.get(t, t)
        toks += [x for x in t.split() if x not in STOP and len(x) > 1]
    return toks


def sim(a: str, b: str) -> float:
    A, B = norm(a), norm(b)
    if not A or not B:
        return 0.0
    hit = sum(any(y == x or (len(x) >= 4 and y.startswith(x)) or (len(y) >= 4 and x.startswith(y)) for y in B) for x in A)
    # Kısa ad uzun adın içinde kalıyorsa ("Brighton" / "Brighton & Hove Albion") güçlü; tek ortak kelime ("Manchester") zayıf.
    return 0.5 * hit / min(len(A), len(B)) + 0.5 * hit / max(len(A), len(B))


def match_one(ev: str, dep: str, candidates: list, thr: float = 0.6):
    """candidates: aynı lig + gün sonuç kayıtları. Tek ve güçlü eşleşme yoksa None (yanlış eşleşme yerine eksik kalır)."""
    scored = sorted(((sim(ev, c["ev"]) + sim(dep, c["deplasman"]), c) for c in candidates if sim(ev, c["ev"]) >= thr and sim(dep, c["deplasman"]) >= thr),
                    key=lambda x: -x[0])
    if not scored or (len(scored) > 1 and scored[0][0] - scored[1][0] < 0.25):
        return None
    return scored[0][1]


def fetch_worker(url: str, days: int = 7) -> dict:
    try:
        req = urllib.request.Request(f"{url}results?days={days}", headers={"User-Agent": "futbol-lab-results/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except Exception as e:  # noqa: BLE001
        return {"hata": str(e), "günler": {}}


def combine(day: str, primary: list, feed: dict) -> dict:
    """primary: football-data.co.uk sezon dosyalarından [{div, ev, deplasman, ms, iy}] (kaynak adları tahminlerle aynı).
    feed: işçinin /results yanıtı. Döner: (div, ev, dep) → {ms, iy, kaynaklar, çelişki}."""
    out = {}
    for r in primary:
        out[(r["div"], r["ev"], r["deplasman"])] = {"ms": r["ms"], "iy": r.get("iy"), "kaynaklar": [{"kaynak": "football-data.co.uk", "alındı": r.get("alındı")}], "çelişki": False}
    fmatches = (feed.get("günler", {}).get(day) or {}).get("maçlar", [])
    return out, fmatches


def resolve(day: str, div: str, ev: str, dep: str, base: dict, fmatches: list) -> dict | None:
    rec = base.get((div, ev, dep))
    # Lig kodu kaynakta eşlenemediyse (div yok) aynı günün bütün maçları aday olur; iki takımın birlikte eşleşmesi gerekir.
    cands = [m for m in fmatches if m.get("div") in (div, None) and (m.get("başlama") or "")[:10] == day]
    f = match_one(ev, dep, cands)
    if f is None:
        return rec
    frec = {"ms": f["ms"], "iy": f.get("iy"), "kaynaklar": f["kaynaklar"], "çelişki": bool(f.get("çelişki"))}
    if rec is None:
        return frec
    merged = dict(rec)
    merged["kaynaklar"] = rec["kaynaklar"] + f["kaynaklar"]
    if list(rec["ms"]) != list(f["ms"]) or (rec.get("iy") and f.get("iy") and list(rec["iy"]) != list(f["iy"])) or f.get("çelişki"):
        merged["çelişki"] = True
    return merged
