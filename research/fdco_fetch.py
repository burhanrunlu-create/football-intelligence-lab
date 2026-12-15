"""football-data.co.uk — haftada en fazla iki kez, hafif otomatik indirme (sitenin "Fair data usage policy" sınırı).

Politika (football-data.co.uk/contact.php, 15.12.2026 okundu): bireysel, ticari olmayan kullanım ve akademik araştırma için
"elle indirme ya da en fazla hafif (haftada en fazla iki kez) otomatik indirme"; bu kullanım için izin istemeye gerek yok.
Kullanıcı kararı gelene kadar KAPALI: yalnızca FDCO_DOWNLOAD=izinli iken çalışır (depo değişkeni).

Bir indirme oturumu: içinde bulunulan sezonun lig dosyaları + fixtures.csv, önbelleğe (CACHE_DIR). Son oturumdan bu yana
3 günden az geçtiyse hiçbir şey indirilmez. Diğer bütün adımlar yalnızca bu önbelleği okur.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))
import bulletin_run as br  # noqa: E402
from futbol_lab.sources import football_data as fd  # noqa: E402

DIVS = ["E0", "E1", "E2", "E3", "SC0", "SC1", "SC2", "SC3", "D1", "D2", "I1", "I2", "SP1", "SP2", "F1", "F2", "N1", "B1", "P1", "T1", "G1"]
MIN_GAP_DAYS = 3.0


def main(cache: str) -> dict:
    if not br.FDCO_ALLOWED:
        return {"durum": "kapalı (izin/karar bekleniyor)"}
    mark = os.path.join(cache, ".fdco_last.json")
    last = json.load(open(mark)) if os.path.exists(mark) else {"t": 0}
    if time.time() - last["t"] < MIN_GAP_DAYS * 86400:
        return {"durum": "bekle", "son_indirme": last.get("utc")}
    now = datetime.now(timezone.utc)
    code = fd.season_code(now.year if now.month >= 7 else now.year - 1)
    got, err = [], []
    os.makedirs(cache, exist_ok=True)
    for div in DIVS:
        try:
            t, _ = br.get(f"{br.BASE}mmz4281/{code}/{div}.csv")
            open(os.path.join(cache, f"{div}_{code}.csv"), "w", encoding="utf-8").write(t)
            got.append(div)
            time.sleep(1.0)
        except Exception as e:  # noqa: BLE001
            err.append(f"{div}: {e}")
    try:
        t, hdr = br.get(br.BASE + "fixtures.csv")
        open(os.path.join(cache, "fixtures.csv"), "w", encoding="utf-8").write(t)
        open(os.path.join(cache, "fixtures.meta.json"), "w").write(json.dumps({"Last-Modified": hdr.get("Last-Modified"), "alındı": now.isoformat()}))
        got.append("fixtures.csv")
    except Exception as e:  # noqa: BLE001
        err.append(f"fixtures.csv: {e}")
    out = {"t": time.time(), "utc": now.isoformat(timespec="seconds"), "indirilen": got, "hatalar": err}
    json.dump(out, open(mark, "w"))
    return out


if __name__ == "__main__":
    print(json.dumps(main(os.environ.get("CACHE_DIR", "data/raw")), ensure_ascii=False))
