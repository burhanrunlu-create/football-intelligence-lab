"""Wikipedia (Wikimedia API) lig sonuç tabloları — izinli, ücretsiz sonuç kaynağı.

* Erişim: resmî MediaWiki API (en.wikipedia.org/w/api.php), açıklayıcı User-Agent ile, ardışık ve az sayıda istek
  (Wikimedia API kuralları). İçerik lisansı CC BY-SA 4.0: kaynak gösterilir ("Kaynak: Wikipedia, CC BY-SA").
* Veri: sezon maddelerindeki "Module:Sports results" tabloları (|match_EV_DEP = 2–1). Yalnızca MAÇ SONU skoru vardır;
  ilk yarı, kart, şut yoktur. Tarih yoktur: aynı iki takımın aynı sahada sezonda bir kez karşılaştığı liglerde
  (çift devreli lig) çift tektir. İskoçya liglerinde aynı eşleşme birden çok oynandığı için kullanılmaz.
* Gönüllüler tarafından girilir: tek başına kesin sayılmaz; diğer kaynaklarla çapraz denetlenir, çelişki işaretlenir.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://en.wikipedia.org/w/api.php"
UA = "futbol-lab-arastirma/1.0 (non-commercial football statistics research; https://burhanrunlu-create.github.io/football-intelligence-lab/)"
LEAGUE_TITLES = {
    "E0": "Premier League", "E1": "EFL Championship", "E2": "EFL League One", "E3": "EFL League Two",
    "D1": "Bundesliga", "D2": "2. Bundesliga", "I1": "Serie A", "I2": "Serie B", "SP1": "La Liga", "SP2": "Segunda División",
    "F1": "Ligue 1", "F2": "Ligue 2", "N1": "Eredivisie", "B1": "Belgian Pro League", "P1": "Primeira Liga",
    "T1": "Süper Lig", "G1": "Super League Greece",
}  # SC0–SC3 bilerek yok: aynı eşleşme sezonda birden çok oynanır, tarih olmadan ayırt edilemez.
LICENSE = "Wikipedia katkıcıları, CC BY-SA 4.0"


def _get(params: dict, tries: int = 4) -> dict:
    """Wikimedia kuralları: açıklayıcı User-Agent, ardışık istek, 429/maxlag'de Retry-After kadar bekleyip yeniden dene."""
    q = urllib.parse.urlencode({**params, "format": "json", "formatversion": 2, "maxlag": 5})
    for i in range(tries):
        req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": UA, "Accept-Encoding": "identity"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == tries - 1:
                raise
            time.sleep(min(120, int(e.headers.get("Retry-After") or 0) or 15 * (i + 1)))
    raise RuntimeError("ulaşılamadı")


def wikitexts(titles: list) -> dict:
    """Tek istekte birden çok sayfa (en çok 50): başlık → (metin, revizyon zamanı)."""
    d = _get({"action": "query", "prop": "revisions", "rvprop": "content|timestamp", "rvslots": "main", "titles": "|".join(titles), "redirects": 1})
    back = {x["to"]: x["from"] for x in d["query"].get("redirects", [])}
    back.update({x["to"]: x["from"] for x in d["query"].get("normalized", [])})
    out = {}
    for p in d["query"]["pages"]:
        if p.get("missing") or not p.get("revisions"):
            continue
        r = p["revisions"][0]
        out[back.get(p["title"], p["title"])] = (r["slots"]["main"]["content"], r["timestamp"])
    return out


def wikitext(title: str) -> tuple[str | None, str | None]:
    d = _get({"action": "query", "prop": "revisions", "rvprop": "content|timestamp", "rvslots": "main", "titles": title, "redirects": 1})
    p = d["query"]["pages"][0]
    if p.get("missing"):
        return None, None
    r = p["revisions"][0]
    return r["slots"]["main"]["content"], r["timestamp"]


def _display(link: str) -> str:
    link = re.sub(r"<[^>]+>|\{\{[^}]*\}\}", "", link).strip()
    m = re.search(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", link)
    return (m.group(2) or m.group(1)).strip() if m else link.strip()


VAL = r"((?:\[\[[^\]]*\]\]|\{\{[^}]*\}\}|\[[^\]]*\]|<[^>]*>|[^|\n\[{<])*)"  # bir parametre değeri: [[..]], {{..}} içindeki | ayırıcı sayılmaz


def parse_results(text: str) -> tuple[list, str | None]:
    names = {k: _display(v) for k, v in re.findall(r"\|\s*name_([A-Za-z0-9]+)\s*=\s*" + VAL, text)}
    upd = re.search(r"\|\s*update\s*=\s*([^\n|]*)", text)
    out = []
    for h, a, cell in re.findall(r"\|\s*match_([A-Za-z0-9]+)_([A-Za-z0-9]+)\s*=\s*" + VAL, text):
        cell = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>|<[^>]+>|\{\{[^}]*\}\}", "", cell)
        cell = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]|\[\[([^\]]*)\]\]", lambda m: m.group(1) or m.group(2), cell)
        cell = re.sub(r"\[\S+\s+([^\]]*)\]", r"\1", cell)  # dış bağlantı metni
        m = re.fullmatch(r"\s*(\d+)\s*[–\-—]\s*(\d+)\s*", cell)
        if m and h in names and a in names:
            out.append({"ev": names[h], "deplasman": names[a], "ms": [int(m.group(1)), int(m.group(2))]})
    return out, (upd.group(1).strip() if upd else None)


def season_results(div: str, season_start: int) -> dict:
    """Bir lig + sezon için tablodaki bütün oynanmış maçlar. Döner: {maçlar, kaynak_sayfa, revizyon, tablo_güncelleme, hata}."""
    base = LEAGUE_TITLES.get(div)
    if not base:
        return {"maçlar": [], "hata": "lig kapsam dışı"}
    title = f"{season_start}–{str(season_start + 1)[-2:]} {base}"
    text, ts = wikitext(title)
    if text is None:
        return {"maçlar": [], "hata": f"madde yok: {title}"}
    res, upd = parse_results(text)
    page = title
    if not res:  # sonuç tablosu ayrı bir şablondan aktarılıyor olabilir
        sec = text[text.find("==Results"):] if "==Results" in text else text[text.find("== Results"):] if "== Results" in text else ""
        for tpl in re.findall(r"\{\{\s*([^{}|\n]+?)\s*\|[^{}]*show_matches", sec) + re.findall(r"\{\{\s*([^{}|\n]*(?:results|Results)[^{}|\n]*)\s*[|}]", sec):
            time.sleep(0.5)
            t2, ts2 = wikitext("Template:" + tpl.strip() if not tpl.strip().startswith("Template:") else tpl.strip())
            if t2:
                res, upd = parse_results(t2)
                if res:
                    page, ts = "Template:" + tpl.strip(), ts2
                    break
    return {"maçlar": res, "kaynak_sayfa": page, "revizyon": ts, "tablo_güncelleme": upd, "hata": None if res else "sonuç tablosu bulunamadı"}


def _templates_in_results(text: str) -> list:
    i = max(text.find("==Results"), text.find("== Results"))
    sec = text[i:i + 3000] if i >= 0 else ""
    names = re.findall(r"\{\{\s*([^{}|\n]+?)\s*\|[^{}]*show_matches", sec) + re.findall(r"\{\{\s*([^{}|\n]*[Rr]esults[^{}|\n]*)\s*[|}]", sec)
    return ["Template:" + n.strip() if not n.strip().startswith("Template:") else n.strip() for n in names]


def all_results(season_start: int, divs: list | None = None) -> dict:
    """Bütün kapsamdaki ligler için en fazla iki toplu istek (maddeler + aktarılan sonuç şablonları)."""
    divs = [d for d in (divs or LEAGUE_TITLES) if d in LEAGUE_TITLES]
    titles = {d: f"{season_start}–{str(season_start + 1)[-2:]} {LEAGUE_TITLES[d]}" for d in divs}
    pages = wikitexts(list(titles.values()))
    out, need = {}, {}
    for d, t in titles.items():
        if t not in pages:
            out[d] = {"maçlar": [], "hata": f"madde yok: {t}"}
            continue
        text, ts = pages[t]
        res, upd = parse_results(text)
        if res:
            out[d] = {"maçlar": res, "kaynak_sayfa": t, "revizyon": ts, "tablo_güncelleme": upd, "hata": None}
        else:
            need[d] = _templates_in_results(text)
    tpls = sorted({x for v in need.values() for x in v})
    tp = {}
    for i in range(0, len(tpls), 40):
        time.sleep(1)
        tp.update(wikitexts(tpls[i:i + 40]))
    for d, cands in need.items():
        out[d] = {"maçlar": [], "hata": "sonuç tablosu bulunamadı"}
        for c in cands:
            if c in tp:
                res, upd = parse_results(tp[c][0])
                if res:
                    out[d] = {"maçlar": res, "kaynak_sayfa": c, "revizyon": tp[c][1], "tablo_güncelleme": upd, "hata": None}
                    break
    return out
