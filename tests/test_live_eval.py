import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "research"))
import bulletin_run as br  # noqa: E402


def rec(i, c, p, score="0-0"):
    a, b = map(int, score.split("-"))
    return {"id": i, "kontrol": c, "dakika": c, "skor": [a, b], "kırmızı": [0, 0], "p": p, "skor_ilk3": [{"skor": "1-0", "olasılık": .3}, {"skor": "1-1", "olasılık": .2}, {"skor": "0-0", "olasılık": .1}],
            "eşleşti": True, "ev": "A", "deplasman": "B", "lig": "L", "kaydedildi": "2026-12-13T15:20:00Z"}


def test_live_eval_appends_first_and_scores(tmp_path):
    d = str(tmp_path)
    f1 = {"2026-12-13": {"kayıtlar": {"7@15": rec(7, 15, [.5, .3, .2]), "8@15": rec(8, 15, [.2, .3, .5])}, "sonuçlar": {}}}
    out = br.live_eval(d, None, f1)
    assert out["durum"] == "sonuçlanan yok"
    # aynı anahtar farklı değerle tekrar gelirse ilk kayıt korunur
    f2 = {"2026-12-13": {"kayıtlar": {"7@15": rec(7, 15, [.1, .1, .8])}, "sonuçlar": {"7": [1, 0]}}}
    out = br.live_eval(d, None, f2)
    assert out["durum"] == "tamam" and out["tüm"]["n"] == 1 and out["bekleyen"] == 1
    assert out["tüm"]["isabet"] == 1.0 and out["tüm"]["skor_ilk3_kapsama"] == 1.0
    assert abs(out["tüm"]["RPS"] - ((.5 - 1) ** 2 + (.8 - 1) ** 2) / 2) < 1e-4
    # sonuçlar kalıcı: işçi artık göndermese de değerlendirme sürer
    out = br.live_eval(d, None, {})
    assert out["tüm"]["n"] == 1
    assert json.load(open(os.path.join(d, "live_results.json"))) == {"7": [1, 0]}


def test_append_first_tolerates_old_format(tmp_path):
    import pandas as pd
    p = str(tmp_path / "c.csv")
    pd.DataFrame([{"tarih": "2026-12-12", "hedef_oran": 3.0, "x": 1}]).to_csv(p, index=False)
    n = br.append_first(p, pd.DataFrame([{"tarih": "2026-12-12", "hedef_oran": 3.0, "kategori": "3 oran civarı", "x": 2}]), ["tarih", "kategori"])
    assert n == 1
    d = pd.read_csv(p)
    assert len(d) == 2 and d.loc[0, "x"] == 1  # eski satır değişmedi
    assert br.append_first(p, pd.DataFrame([{"tarih": "2026-12-12", "hedef_oran": 3.0, "kategori": "3 oran civarı", "x": 3}]), ["tarih", "kategori"]) == 0
