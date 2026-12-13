"""Başarısız tahminlerin maç sonrası incelemesi: "şans" dışındaki nedenler veriyle aranır.

Her başarısız tahmin için gerçek maç istatistikleri (şut, isabetli şut, korner, kart — football-data.co.uk yayımlayınca),
maç önü ve kapanış piyasa oranları ve takımların son form verisi incelenir. Her bulgu sayısal kanıtıyla yazılır.
Hiçbir bulgu yoksa ya da veri yoksa bu açıkça söylenir: her hatanın açıklanabilir olduğu varsayılmaz.

Sınıflar (bir tahminde birden çok bulgu olabilir; "ana neden" öncelik sırasıyla seçilir):
  kırmızı kart             — maçı sayısal eşitsizlikle oynanmış maç
  geç bilgi / piyasa hareketi — kapanış oranı tahmine karşı belirgin kaydı (kadro, sakatlık vb. maç önü bilgi eksikliği adayı)
  model güç/tempo hatası    — oyun istatistikleri de tahminin tersine (model takımı/maçı yanlış okumuş)
  bitiricilik / şans        — oyun istatistikleri tahmini destekliyor ama skor tutmadı
  form değişimi             — takımın son 5 maçı sezon ortalamasından belirgin farklı (model bunu yeterince yansıtmamış olabilir)
  model–piyasa ayrışması    — tahmin anında model piyasadan belirgin farklıydı
  veri yetersizliği         — takımların bu sezon az maçı vardı
  doğal belirsizlik         — yukarıdakilerin hiçbiri yok ve olasılık zaten sınırlıydı
"""
from __future__ import annotations

import math

PRIORITY = ["kırmızı kart", "geç bilgi / piyasa hareketi", "model güç/tempo hatası", "bitiricilik / şans", "form değişimi",
            "model–piyasa ayrışması", "veri yetersizliği", "doğal belirsizlik", "açıklanamadı (istatistik bekleniyor)"]


def _num(x):
    try:
        v = float(x)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def _implied(o):
    o = [_num(x) for x in o]
    if any(x is None or x <= 1 for x in o):
        return None
    inv = [1 / x for x in o]
    s = sum(inv)
    return [x / s for x in inv]


def _side(sel: str):
    """Seçeneğin ilgilendirdiği taraf: 0 ev, 2 deplasman, 1 beraberlik; gol seçenekleri için None."""
    return {"MS 1": 0, "İY 1": 0, "ÇŞ 1X": 0, "MS 2": 2, "İY 2": 2, "ÇŞ X2": 2, "MS X": 1, "İY X": 1}.get(sel)


def analyse(sel: str, p: float, market_p: float | None, data_level: str, stats: dict, form: dict | None = None,
            league_avg: dict | None = None) -> dict:
    """stats: home_shots, away_shots, home_sot, away_sot, home_corners, away_corners, home_red, away_red,
    open_odds [1,X,2] (tahmin anı), close_odds [1,X,2] (kapanış), goals [ev, dep].
    form: {ev_son5_ppg, ev_sezon_ppg, dep_son5_ppg, dep_sezon_ppg}. league_avg: {sot_total, shots_total}."""
    f = []
    hs, as_ = _num(stats.get("home_shots")), _num(stats.get("away_shots"))
    ht, at = _num(stats.get("home_sot")), _num(stats.get("away_sot"))
    hr, ar = _num(stats.get("home_red")) or 0, _num(stats.get("away_red")) or 0
    side = _side(sel)
    has_stats = ht is not None and at is not None
    if hr or ar:
        f.append(("kırmızı kart", f"kırmızı kart: ev {int(hr)}, deplasman {int(ar)}"))
    po, pc = _implied(stats.get("open_odds") or []), _implied(stats.get("close_odds") or [])
    if po and pc and side is not None:
        mv = pc[side] - po[side]
        if mv <= -0.06:
            f.append(("geç bilgi / piyasa hareketi", f"piyasa olasılığı tahmin anından kapanışa {100 * po[side]:.0f}% → {100 * pc[side]:.0f}% düştü (kadro/sakatlık gibi maç önü bilgi eksikliği adayı)"))
    if has_stats:
        if side in (0, 2):
            mine, theirs = (ht, at) if side == 0 else (at, ht)
            if mine - theirs <= -3:
                f.append(("model güç/tempo hatası", f"oyun da tahminin tersine: isabetli şut {int(mine)}–{int(theirs)} (şut {int((hs if side == 0 else as_) or 0)}–{int((as_ if side == 0 else hs) or 0)})"))
            elif mine - theirs >= 2:
                f.append(("bitiricilik / şans", f"tahmin edilen taraf oyunda üstündü ama kazanamadı: isabetli şut {int(mine)}–{int(theirs)}"))
        elif side == 1:
            if abs(ht - at) >= 5:
                f.append(("model güç/tempo hatası", f"beraberlik beklenen maçta tek taraflı oyun: isabetli şut {int(ht)}–{int(at)}"))
        elif "Üst" in sel or "Alt" in sel:
            tot = ht + at
            avg = (league_avg or {}).get("sot_total") or 8.5
            goals = sum(stats.get("goals") or [0, 0])
            if "Üst" in sel:
                if tot <= avg - 3:
                    f.append(("model güç/tempo hatası", f"düşük tempolu maç: toplam isabetli şut {int(tot)} (lig ort. {avg:.1f}) — model gol beklentisini yüksek tutmuş"))
                elif tot >= avg:
                    f.append(("bitiricilik / şans", f"pozisyon vardı, gol çıkmadı: toplam isabetli şut {int(tot)} (lig ort. {avg:.1f}), gol {int(goals)}"))
            else:
                if tot >= avg + 3:
                    f.append(("model güç/tempo hatası", f"beklenenden açık maç: toplam isabetli şut {int(tot)} (lig ort. {avg:.1f})"))
                elif tot <= avg - 2:
                    f.append(("bitiricilik / şans", f"az pozisyondan çok gol: toplam isabetli şut {int(tot)}, gol {int(goals)}"))
    if form and side in (0, 2):
        k = "ev" if side == 0 else "dep"
        o = "dep" if side == 0 else "ev"
        d_me = (form.get(f"{k}_son5_ppg") or 0) - (form.get(f"{k}_sezon_ppg") or 0)
        d_op = (form.get(f"{o}_son5_ppg") or 0) - (form.get(f"{o}_sezon_ppg") or 0)
        if d_me <= -0.6:
            f.append(("form değişimi", f"tahmin edilen takımın son 5 maçı zayıf: maç başı {form[f'{k}_son5_ppg']:.1f} puan (sezon {form[f'{k}_sezon_ppg']:.1f})"))
        if d_op >= 0.6:
            f.append(("form değişimi", f"rakip formda: son 5 maçta maç başı {form[f'{o}_son5_ppg']:.1f} puan (sezon {form[f'{o}_sezon_ppg']:.1f})"))
    if market_p is not None and p - market_p > 0.07:
        f.append(("model–piyasa ayrışması", f"model {100 * p:.0f}%, piyasa {100 * market_p:.0f}% — piyasa daha temkinliydi"))
    if data_level in ("düşük", "orta"):
        f.append(("veri yetersizliği", f"veri yeterliliği: {data_level}"))
    if not f:
        f.append(("doğal belirsizlik", f"modelin olasılığı {100 * p:.0f}% idi; maç istatistikleri belirgin bir hata göstermiyor") if has_stats
                 else ("açıklanamadı (istatistik bekleniyor)", "maç istatistikleri (şut, kart, kapanış oranı) henüz yayımlanmadı; yayımlanınca yeniden incelenir"))
    main = min(f, key=lambda x: PRIORITY.index(x[0]))
    return {"ana_neden": main[0], "bulgular": [{"sınıf": c, "kanıt": e} for c, e in f], "istatistik_var": has_stats}
