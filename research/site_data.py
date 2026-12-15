"""Arayüz ekranları için özet dosyaları üretir: results/coverage.json ve results/hypotheses.json.
Yalnızca mevcut sonuç dosyalarını ve önbellekteki ham veriyi okur; yeni bir değerlendirme yapmaz."""
from __future__ import annotations

import json
import os

import pandas as pd

from data import fetch
from devdata import sealed_cutoffs
from futbol_lab.sources import football_data as fd

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
DIVS = ["T1", "E0", "SP1", "I1", "D1", "F1", "E1", "SP2", "I2", "D2", "F2"]


def j(name):
    p = os.path.join(RES, name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def coverage():
    reg = json.load(open(os.path.join(HERE, "lockbox_registry.json"), encoding="utf-8"))
    roles = {}
    for e in reg.values():
        for mid in e["match_ids"]:
            roles[mid] = "mühürlü" if e.get("status") == "mühürlü" else "açılmış kilitli set"
    cut = sealed_cutoffs()
    rows = []
    for div in DIVS:
        try:
            df = fd.load_many(fetch(div, 2017, 2026))
        except Exception as e:  # noqa: BLE001
            rows.append({"lig": fd.LEAGUE_NAMES.get(div, div), "hata": str(e)})
            continue
        for season, g in df.groupby("season"):
            played = g[g["match_status"] == "oynandı"]
            code = season.replace("/", "")
            sealed_season = div in cut and code >= cut[div]
            r = g["match_id"].map(roles).fillna("")
            rows.append({
                "lig": fd.LEAGUE_NAMES.get(div, div), "kod": div, "sezon": season, "oynanan": int(len(played)),
                "hükmen": int((g["match_status"] == "hükmen").sum()),
                "oran_kapsamı": round(float(played[["odds_home", "odds_draw", "odds_away"]].notna().all(1).mean()), 3) if len(played) else None,
                "isabetli_şut_kapsamı": round(float(played["home_sot"].notna().mean()), 3) if len(played) else None,
                "devre_skoru_kapsamı": round(float(played["ht_home_goals"].notna().mean()), 3) if len(played) else None,
                "rol": ("mühürlü" if (r == "mühürlü").any() or sealed_season else
                        "açılmış kilitli set" if (r == "açılmış kilitli set").any() else
                        "geliştirme" if div in cut else "yalnız ileriye dönük günlük"),
            })
    sb = j("inplay_study.json")
    return {"football_data": rows,
            "statsbomb": {"kapsam": sb.get("kaynak"), "maç": sb.get("maç"),
                          "içerik": "gerçek xG, şut, gol dakikası, kart, oyuncu değişikliği, ilk 11, pas ve pres sayıları",
                          "rol": "yalnız araştırma (2015/16; kilitli setlerle örtüşmez)"},
            "eksik_veri": [
                "Oranların gerçek kayıt zamanı (known_at): kaynakta yok → oranlar model girdisi değil",
                "Sakatlık, ceza, kadro haberleri: erişilebilir ücretsiz kaynakta yok",
                "Kupa ve Avrupa maçları (yorgunluk ve ligler arası güç için): football-data yalnız lig maçlarını içerir",
                "Gerçek xG (güncel sezonlar): yalnız StatsBomb 2015/16 açık verisi; güncel ligler için isabetli şut vekil olarak kullanılıyor",
                "Başlama saatinin saat dilimi: bilinmiyor → sonuç ertesi günden itibaren girdi",
            ]}


def hypotheses():
    dyn, inp, sty, diag = j("dynamics_study.json"), j("inplay_study.json"), j("style_study.json"), j("model_diagnostics.json")
    lbE = j("lockbox_multi_E.json")
    g = dyn.get("gruplar", {})

    def d(name):
        x = g.get(name, {}).get("rps", {})
        if not x:
            return "çalıştırılmadı", "açık"
        lo, hi = x["aralık"]
        verdict = "geliştirmede destekleniyor" if hi < 0 else "geliştirmede tahmini kötüleştiriyor" if lo > 0 else "geliştirmede etkisiz/belirsiz"
        return f"v1'e eklenince RPS farkı {x['fark']:+.5f} [%90: {lo:+.5f}; {hi:+.5f}]", verdict

    H = []

    def add(no, alan, hip, veri, sonuç, durum):
        H.append({"no": no, "alan": alan, "hipotez": hip, "veri": veri, "sonuç": sonuç, "durum": durum})

    for n in (3, 5, 10, 20):
        add(f"H-F{n}", "Form", f"Son {n} maçın puan ve averajı, güç farkına ek bilgi taşır.", "football-data, 6 lig", *d(f"form_{n}"))
        add(f"H-R{n}", "Rakibe göre düzeltilmiş performans", f"Son {n} maçta rakip gücüne göre düzeltilmiş averaj ek bilgi taşır.", "football-data, 6 lig", *d(f"düzeltilmiş_form_{n}"))
    add("H-V", "İç saha / deplasman", "Takımın yalnız iç saha (ev sahibi için) ve deplasman (konuk için) formu ek bilgi taşır.", "football-data", *d("iç_dış_saha_formu"))
    add("H-SOT", "xG / isabetli şut", "Son 10 maçın isabetli şut payı, sonuçlardan daha kalıcı bir güç ölçüsüdür.", "football-data (vekil)", *d("isabetli_şut_payı"))
    add("H-LUCK", "xG / skor farkı", "Gol − beklenen gol (bitiricilik şansı) ortalamaya döner.", "football-data", *d("bitiricilik_şansı"))
    xs = inp.get("xg_skor", {})
    if xs:
        add("H-XG", "Gerçek xG", "Sezonun ilk yarısındaki xG farkı, ikinci yarı averajını averajın kendisinden daha iyi öngörür; bitiricilik (G−xG) kalıcı değildir.",
            "StatsBomb 2015/16", f"korelasyon: xG farkı→averaj {xs.get('ilk_yarı_xG_farkı→ikinci_yarı_averajı_korelasyon')}, averaj→averaj {xs.get('ilk_yarı_averajı→ikinci_yarı_averajı_korelasyon')}, G−xG kalıcılığı {xs.get('bitiricilik(G−xG)_kalıcılığı_korelasyon')} ({xs.get('takım')} takım)",
            "tek sezonda destekleniyor")
    add("H-HALF", "İlk/ikinci yarı", "Takımların ikinci yarı eğilimi (2. yarı averajı − 1. yarı) kalıcıdır ve tahmine katkı sağlar.", "football-data devre skorları", *d("ikinci_yarı_eğilimi"))
    add("H6", "Dinlenme ve yorgunluk", "Dinlenme günü farkı sonucu etkiler.", "football-data (yalnız lig maçları)", *d("dinlenme"))
    add("H-LOAD", "Fikstür yoğunluğu", "Son 14 günde oynanan maç sayısı farkı sonucu etkiler.", "football-data (kupa maçları eksik)", *d("fikstür_yoğunluğu"))
    add("H-PHASE", "Sezon evresi", "Sezon başı ve sonunda sonuç dağılımı güç farkından farklı davranır.", "football-data", *d("sezon_evresi"))
    add("H8-MOT", "Puan durumu", "Hedefsiz takım / düşme ya da şampiyonluk mücadelesi sonucu etkiler.", "football-data", *d("puan_durumu_motivasyonu"))
    add("H-RANK", "Puan durumu", "Puan tablosundaki sıra farkı güç farkına ek bilgi taşır.", "football-data", *d("puan_durumu_sırası"))
    gz = inp.get("gol_zamanlaması", {})
    if gz:
        add("H-TIME", "15 dakikalık gol zamanlaması", "Gollerin dakikalara dağılımı düzgün değildir ve ligden lige farklıdır.", "StatsBomb 2015/16",
            f"0–15: {gz['tüm'].get('0-15')}, 75–90: {gz['tüm'].get('75-90')}, 90+: {gz['tüm'].get('90+')}; ilk yarı payı {gz.get('ilk_yarı_payı')}; lig farkı ki-kare {gz['lig_farkı_ki_kare']['değer']} (sd {gz['lig_farkı_ki_kare']['serbestlik']})",
            "destekleniyor (gol yoğunluğu maç ilerledikçe artıyor)")
    sd = inp.get("skor_durumu", {})
    if sd:
        add("H-STATE", "Öne geçme / geriye düşme", "Geriye düşen takım üretimini artırır, öne geçen takım düşürür.", "StatsBomb 2015/16",
            "; ".join(f"{k}: xG/90 {v['xG_90']} (kendi ort. ×{v['kendi_ortalamasına_oran']})" for k, v in sd.items()),
            "kısmen: geride kalan kendi ortalamasının biraz üstünde, ama 1 önde olan da gol/xG'de yüksek (kontra ve rakip açılması)")
    rk = inp.get("kırmızı_kart", {})
    if rk:
        add("H-RED", "Kırmızı kart", "Sayıca eksik kalan takımın üretimi düşer, rakibinki artar.", "StatsBomb 2015/16",
            f"eksik: ×{rk['eksik (sayıca az)']['kendi_ortalamasına_oran']}, rakip eksik: ×{rk['rakip eksik (sayıca fazla)']['kendi_ortalamasına_oran']} ({rk['maç_sayısı']} maç)",
            "destekleniyor")
    cm = inp.get("canlı_model", {}).get("yeniden_oynatma", {})
    if cm:
        add("H-LIVE", "Canlı model", "Zaman profili, skor durumu ve kırmızı kart düzeltmeleri canlı tahmini iyileştirir.", "StatsBomb 2015/16 yeniden oynatma",
            "; ".join(f"{t}. dk: {v['tam_eksi_sade']['fark']:+.4f} [{v['tam_eksi_sade']['aralık'][0]:+.4f}; {v['tam_eksi_sade']['aralık'][1]:+.4f}]" for t, v in cm.items() if t != "0"),
            "destekleniyor (45–75. dakikalar)")
    rot = inp.get("rotasyon", {})
    if rot:
        add("H-ROT", "Rotasyon", "İlk 11'de çok değişiklik yapan takım performans kaybeder.", "StatsBomb 2015/16 ilk 11",
            f"değişiklik başına xG farkı eğimi {rot.get('eğim_değişiklik_başına')}; 0–1 değişiklik {rot['0-1']['xG_farkı_sezon_ortalamasına_göre']}, 4+ {rot['4+']['xG_farkı_sezon_ortalamasına_göre']}",
            "zayıf destek (karıştırıcılar kontrol edilmedi)")
    add("H-INJ", "Oyuncu, sakatlık, ceza", "Eksik oyuncular sonucu etkiler.", "—", "Erişilebilir kaynakta sakatlık/ceza verisi yok", "veri nedeniyle beklemede")
    if sty:
        k = sty.get("katsayılar(xG farkı artığı)", {})
        sig = [c for c, v in k.items() if v.get("sıfırı_dışlıyor") and c != "sabit"]
        add("H-STYLE", "Oyun karakteristiği / taktik eşleşme", "Stil farkları ve stil etkileşimleri, güç farkının açıklayamadığı xG farkını açıklar.", "StatsBomb 2015/16",
            f"R² (çapraz doğrulama) {sty.get('R2_çapraz_doğrulama')}; sıfırı dışlayan: {', '.join(sig) or 'yok'}; etkileşimler anlamsız",
            "zayıf: ileri pres payı farkı küçük katkı; taktik etkileşim desteklenmedi")
    if diag:
        cmpd = diag.get("karşılaştırmalar", {})
        add("H-KNN", "Benzer maç motoru", "Benzer tarihsel maçların sonuç dağılımı, model kadar iyi tahmin verir.", "football-data",
            f"kNN − v6: {cmpd.get('knn_eksi_v6', {}).get('fark')} {cmpd.get('knn_eksi_v6', {}).get('aralık')}", "desteklenmedi (açıklama aracı olarak kullanılıyor)")
        ga = diag.get("görüş_ayrılığı", [])
        if ga:
            add("H-DIS", "Görüş ayrılığı", "v1 ile v5 ayrıştıkça hata artar.", "football-data",
                f"en düşük ayrılık diliminde v6 RPS {ga[0]['v6_rps']}, en yüksekte {ga[-1]['v6_rps']}; yüksek ayrılıkta v5 belirgin kötü ({ga[-1]['v5_rps']})", "kısmen destekleniyor")
        add("H-CAL", "Kalibrasyon", "Modeller iyi kalibre edilmiştir (ECE < 0,02).", "football-data",
            ", ".join(f"{m}: {v['ece']}" for m, v in diag.get("modeller", {}).items()), "destekleniyor")
        add("H-GEN", "Ligler arası genellenebilirlik", "Bir ligde kurulan model başka liglerde neredeyse aynı başarıyı verir.", "football-data, 6 lig",
            "bkz. model karşılaştırma ekranı (çapraz lig RPS tablosu)", "destekleniyor (farklar çoğunlukla < 0,001)")
    lb = j("league_base_study.json")
    if lb:
        add("H-DRAW-LIG", "Ligler arası farklar", "Lige özgü taban sonuç dağılımı (özellikle Bundesliga beraberlikleri) v1s'yi iyileştirir (model teşhisinin otomatik ürettiği aday).",
            "football-data, 6 lig", f"genel {lb['genel']['fark']:+.5f} {lb['genel']['aralık']}; Bundesliga {lb['lig']['Bundesliga']['fark']:+.5f} {lb['lig']['Bundesliga']['aralık']}",
            "geliştirmede desteklenmedi (yoğunlaşma büyük olasılıkla çoklu karşılaştırma etkisi)")
    wk = j("weekly_2026_12_14.json")
    if wk:
        a20, b20 = wk["H20a_piyasadan_iyimser"]["1X2"], wk["H20b_model_piyasa_karışımı"]
        add("H20", "Model–piyasa ayrışması (kör test H17)", "Model piyasadan >5 puan iyimser olduğunda fazla iyimserdir; model piyasaya çekilirse isabet artar.",
            "football-data, 21 lig, 2022/23–2024/25 (kayan ayar)",
            f"1X2 >5 puan iyimser {a20['seçenek']} seçenek: model {a20['model_ort']:.3f}, piyasa {a20['piyasa_ort']:.3f}, gerçekleşme {a20['gerçekleşme']:.3f}; "
            f"en iyi model ağırlığı her sezon 0 (RPS model {b20['1X2_RPS']['model']}, piyasa {b20['1X2_RPS']['piyasa']})",
            "geliştirmede destekleniyor; piyasa girdisi (Z5) → yalnızca ileriye dönük gölge sınama")
        h21 = wk["H21_sezon_içi_hedef"]["aday − v5g (alt/üst log-loss)"]
        add("H21", "Toplam gol (kör test H18/H19c)", "v5g'nin büzme hedefi olarak sezon içi lig ortalaması (önceki sezonla n/(n+100) karışımı) 2,5 alt/üst tahminini iyileştirir.",
            "football-data, 21 lig, 2022/23–2024/25 (kayan ayar)", f"log-loss {h21['fark']:+.5f} [%90: {h21['%90'][0]:+.5f}; {h21['%90'][1]:+.5f}], 3/3 sezon; beş büyük ligde ≈0",
            "geliştirmede destekleniyor → gölge model (ön kayıt: preregistration_H21_shadow.md)")
        h22 = wk["H22_mekân_ve_son5"]["M3 (+ikisi) − M0"]
        add("H22", "Toplam gol (kullanıcı listesi H19a,b)", "Mekâna özel toplam gol ve son 5 maç golü, yeniden kalibre edilmiş v5g'ye ek bilgi katar.",
            "football-data, 21 lig, 2022/23–2024/25 (kayan ayar)", f"log-loss {h22['fark']:+.5f} [%90: {h22['%90'][0]:+.5f}; {h22['%90'][1]:+.5f}] (büyük kısmı mekân)",
            "istatistiksel olarak anlamlı, pratik eşiğin (0,001) altında; aktif modele alınmadı")
    add("H-EURO", "Avrupa kupaları, ligler arası güç", "Avrupa maçlarından ligler arası güç farkı ölçülebilir.", "—", "Kupa maçı verisi erişilebilir kaynakta yok", "veri nedeniyle beklemede")
    for name, hid, hyp in [("lockbox_t1_A.json", "H9", "v3 (Elo ayarları + yükselen takım önseli) v1'den iyidir."),
                           ("lockbox_t1_B.json", "H11", "Zaman ağırlıklı Poisson (v4) v1'den iyidir."),
                           ("lockbox_multi_D.json", "H12", "v6 = ½(v1 + v5), v1'den iyidir."),
                           ("lockbox_multi_E.json", "H13", "v8 = ½(v1s + v5), yürürlükteki v6'dan iyidir.")]:
        x = j(name)
        if x:
            rr = x["rps"]
            add(hid, "Model (kilitli set)", hyp, x.get("amaç", ""),
                f"{x['yeni']} − {x['eski']}: RPS {rr['diff']:+.5f} [%90: {rr['ci_low']:+.5f}; {rr['ci_high']:+.5f}], {x['maç_sayısı']} maç",
                rr["verdict"])
    return H


if __name__ == "__main__":
    json.dump(coverage(), open(os.path.join(RES, "coverage.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(hypotheses(), open(os.path.join(RES, "hypotheses.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("tamam")
