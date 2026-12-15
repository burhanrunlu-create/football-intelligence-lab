# Bulgular — gerçek veri (Süper Lig ve beş büyük lig)

Tarih: 2026-12-11 · Kaynak: football-data.co.uk, T1, 2017/18 – 2026/27 (7 Aralık 2026'ya kadar), 3214 maç.

## 1. Veri kalitesi

| Bulgu | Ne yapıldı |
|---|---|
| Kritik hata yok; analiz edilebilirlik puanı 77,3 | Tahmin kapısı açık |
| Oranların satır bazında kayıt zamanı **yok** (kaynak yalnızca "cuma/salı öğleden sonra toplanır" politikasını belirtiyor) | `odds_known_at` boş; oranlar model girdisi değil, yalnızca piyasa referansı. Puanın "oran zamanı doğrulanmış" bileşeni %0 |
| Başlama saatinin saat dilimi belirtilmemiş; 2017/18–2018/19'da saat hiç yok | Bir maçın sonucu ancak ertesi günden itibaren girdi olur |
| 2022/23'te 29 **hükmen 3-0** sonuç (Şubat 2023 depremi sonrası Gaziantep ve Hatayspor'un çekilmesi) | Çıkarım kuralı (3-0 + oran yok); güç, form, eğitim ve değerlendirmeye alınmaz (U06) |
| "Erzurum BB" (2018/19, 2020/21) = "Erzurumspor" (2026/27): 2022'deki ad değişikliği | Açık eşleme tablosu (`TEAM_ALIASES`) |
| 2025/26'dan itibaren kaynaktaki ortalama bahis marjı 1,064 → 1,082 (yapısal kayma) | Anomali sinyalleri lig+sezon içinde ölçekleniyor |

## 2. Model sürümleri (ön kayıtlı kilitli set A: 2023/24 + 2024/25, 722 maç)

Ön kayıt: `preregistration_t1_A.md` (commit `9e97513`, açılıştan önce). Sonuç: `results/lockbox_t1_A.json`.

| | RPS | log-loss |
|---|---|---|
| v1 (Elo, varsayılan) | 0,19099 | 0,95503 |
| v3 (doğrulamada ayarlanmış Elo) | 0,19281 | 0,96102 |
| Fark v3 − v1 (%90 aralık) | +0,00182 [0,00040; 0,00325] | +0,00598 [0,00176; 0,01007] |
| Karar | **KÖTÜLEŞME** | **KÖTÜLEŞME** |
| Kapanış öncesi piyasa | 0,18497 | |
| Kapanış piyasası | 0,18320 | |

- Ön kayıttaki kurala göre v3 **yürürlüğe alınmadı**; yürürlükteki sürüm v1.
- Doğrulama sezonunda (n=313) v3 daha iyi görünüyordu (0,20725'e karşı 0,20840). 108 ayar arasından seçim yapmak doğrulama sonucunu iyimser kıldı; kilitli set bunu ortaya çıkardı.
- Her iki model de piyasanın belirgin biçimde gerisinde (v1 − kapanış öncesi piyasa ≈ +0,006 RPS).
- Kilitli set A artık kullanılmış durumda. B sonradan v4 için açıldı (aşağıda). C (2026/27'nin ilk 126 maçı) mühürlü.

## 2b. Kilitli set B (2025/26, 306 maç): v4 (gol sayısına dayalı Poisson) vs v1

Ön kayıt: `preregistration_t1_B.md` (commit `9c92535`, açılıştan önce). Sonuç: `results/lockbox_t1_B.json`.

| | RPS | log-loss |
|---|---|---|
| v1 | 0,19287 | 0,98851 |
| v4 | 0,19496 | 1,00086 |
| Fark v4 − v1 (%90 aralık) | +0,00209 [−0,00200; +0,00617] | +0,01235 [−0,00382; +0,02780] |
| Karar | **BELİRSİZ** | **BELİRSİZ** |
| Kapanış öncesi / kapanış piyasası | 0,18605 / 0,18580 | |

- Kurala göre v1 yürürlükte kalıyor; B kullanılmış sayılıyor. "BELİRSİZ" sonucu "fark yok" demek değil: nokta tahmini v4 aleyhine, ancak veri iki yönde de karar vermeye yetmiyor.
- **Yöntem dersi:** Ön kayıtta %90 aralığın yarı genişliğini ≈ 0,002–0,003 öngörmüştüm; gerçekte ≈ 0,004 çıktı. Tek sezonluk (≈300 maç) kilitli setler, 0,001–0,002 RPS düzeyindeki gerçek farkları ayırt etmeye yetmiyor. Sonraki karşılaştırmalar için daha büyük kilitli setler gerekiyor: birden fazla sezonu birleştirmek, başka ligler eklemek veya ileriye dönük günlükte maç biriktirmek.
- Geliştirme aşamasında düşük skor düzeltmesi (ρ = −0,08) doğrulama sonucunu iyileştirmedi (H5 desteklenmedi).

## 2c. Beş büyük lig (Premier League, La Liga, Serie A, Bundesliga, Ligue 1)

### Geliştirme (2017/18 – 2022/23; yeni ayar yapılmadan)
- 2022/23 doğrulamasında (1826 maç) v4, v1'den açıkça kötü (+0,0031 RPS). Süper Lig'de seçilen ayar diğer liglere taşınmadı. Form ekleme (v2) v1'le pratikte aynı (−0,00005).
- Kayıp sezon başında (Ağustos–Ekim +0,0075), yükselen takımların maçlarında ve Premier League'de yoğunlaşıyordu.
- **Ev avantajı dinamiği (D1):** Gerçekleşen ev avantajı (log ev/deplasman gol) 2018/19'da 0,248, seyircisiz 2020/21'de 0,109, 2022/23'te 0,254. Zaman ağırlıklı Poisson, 2022 yazında ev avantajını 0,183 tahmin ediyordu.
- Seyircisiz dönem terimi ve yükselen takım önseli (v5) yönü doğru düzeltti, ancak etkisi küçüktü (≈0,0001–0,0002 RPS).
- v4 bir sezonda v1'den iyi, diğerinde kötüydü. Eşit ağırlıklı ortalama (v6) üç geliştirme sezonunun ikisinde açıkça daha iyi, birinde sınırda kötüydü.

### Kilitli set D (2023/24 + 2024/25, 3504 maç): v6 vs v1
Ön kayıt: `preregistration_multi_D.md` (commit `42ca820`). Sonuç: `results/lockbox_multi_D.json`.

| | RPS | log-loss |
|---|---|---|
| v1 | 0,19762 | 0,98074 |
| v6 = ½(v1 + v5) | 0,19693 | 0,97832 |
| Fark (%90 aralık) | −0,00069 [−0,00122; −0,00014] | −0,00242 [−0,00406; −0,00075] |
| Karar | **DAHA İYİ** | **DAHA İYİ** |
| Kapanış öncesi / kapanış piyasası | 0,19121 / 0,19036 | |

- Kurala göre **v6, beş ligde yürürlüğe alındı**. Süper Lig'de test edilmediği için orada v1 sürüyor (`INCUMBENT_BY_LEAGUE`).
- Etki küçük: piyasa hâlâ yaklaşık 0,006 RPS önde.
- Lig bazında (betimleyici): Bundesliga −0,0011, La Liga −0,0006, Ligue 1 −0,0004, Premier League −0,0016, Serie A +0,0002.
- Büyük kilitli set beklenen gücü verdi: %90 aralığın yarı genişliği ≈ 0,0005 (Süper Lig B'de ≈ 0,004).
- Mühürlü kalanlar: E (2025/26, 1752 maç), F (2026/27'nin 657 maçı), Süper Lig C (126 maç).

## 3. Anomali tespiti (yalnızca kilitli olmayan sezonlar, eklenmiş bilinen hatalarla)

Eşik ilk yarıda yanlış alarm ≤ %1 olacak şekilde seçildi, sonuçlar ikinci yarıdan (`results/anomaly_t1.json`):

| | Yakalama | Yanlış alarm | Kesinlik |
|---|---|---|---|
| Bağımsız yarı (tohum 2) | %80,6 | %0,41 | %86,2 |

- Tüm sezonlarla yapılan bir denemede, küresel ölçekli dedektör 2025/26 marj kayması yüzünden **%16 yanlış alarm** üretti. Bu sorun, yanlış alarm oranı yakalama oranıyla birlikte raporlandığı için hemen görüldü. Sezon içi ölçeklemeden sonra aynı denemede yakalama %92,2, yanlış alarm %0,45.
- Hata türüne göre örnek sayısı küçük (≈9–19); türe göre oranlar oynak.
- Ham veride işaretlenen 12 satırın çoğu hata değil, gerçek durum gibi görünüyor (sezon sonu maçları, mali çöküş yaşayan Karabükspor). Bunlar silinmiyor, insan incelemesine sunuluyor.

## 4. Sonraki adımlar

1. ~~v4 için ön kayıt ve kilitli set B~~ → yapıldı, sonuç BELİRSİZ.
2. ~~İleriye dönük günlük~~ → `forward.yml` ile her gün çalışıyor (`prospective-log` dalı). Kapsam beş ikinci lige genişletildi: kaynağın fikstür dosyası çoğu zaman yalnızca alt ligleri içeriyor, bu ligler gerçek zaman damgalı tahminlerin daha hızlı birikmesini sağlıyor. Modeller bu liglerde hiç sınanmadı; özetlerde "sınanmadı" etiketi var.
3. Kayıt zamanı olan bir oran kaynağı bulunursa H4'ü (oran girdisinin katkısı) test etmek. İleriye dönük günlükteki `odds_known_by` alanı bu verinin kendisini biriktiriyor.
4. ~~Kilitli setlerin gücünü artırmak~~ → beş lig eklendi, kilitli set D ile v6 yürürlüğe alındı.
5. Süper Lig'de v6'yı sınamak: kilitli set C (126 maç) tek başına güçsüz. İleriye dönük günlükte yeterli maç (ön kayıtta belirlenecek) biriktiğinde değerlendirmek.
6. ~~Kilitli set E için aday: ev avantajını hızlı izleyen terim (v7)~~ → geliştirmede elendi, E açılmadı (aşağıda).

## 5. v7 geliştirmesi: ev avantajını daha hızlı izlemek (beş lig, 2021/22–2024/25)

Poisson bileşeninde takım güçleri sabit tutulup ev avantajı daha kısa yarı ömürlü ağırlıklarla (120 / 240 / 365 gün) yeniden tahmin edildi; v7 = ½(v1 + bu Poisson). 2023/24–2024/25 kilitli set D'ydi; burada yalnızca geliştirme verisi olarak kullanıldı. Sonuç: `results/develop_v7_multi.json`.

| Sezon | v6 RPS | v7 (120 gün) − v6 | %90 aralık |
|---|---|---|---|
| 2021/22 | 0,20071 | +0,00004 | [−0,00001; +0,00009] |
| 2022/23 | 0,20349 | +0,00002 | [−0,00002; +0,00007] |
| 2023/24 | 0,19377 | −0,00001 | [−0,00008; +0,00005] |
| 2024/25 | 0,20009 | −0,00005 | [−0,00012; +0,00001] |

- Etki dört sezonda da ±0,00005 RPS civarında. Bu, önemli kabul edilen en küçük farkın (0,002) yaklaşık kırkta biri ve iki sezonda yönü bile ters. Yarı ömür kısaldıkça ne etki büyüyor ne de tutarlı hale geliyor.
- **Karar: v7 kilitli set E'ye götürülmedi.** Kilitli set tek kullanımlık. Beklenen etkisi ölçülemeyecek kadar küçük bir aday için harcanması, ileride daha umut verici bir aday için gereken sınamayı imkânsız kılar.
- **Ders (D1):** Ev avantajı sezonlar arasında belirgin biçimde değişse de bu değişim, takım güçlerinin zaman ağırlıklı tahmini ve v1 ile ortalama tarafından zaten büyük ölçüde soğuruluyor. Kalan fark tahmin isabetine yansımıyor.
- `home_xi` seçeneği kodda kalıyor; varsayılan kapalı, yürürlükteki sürümlerin çıktısı değişmiyor.

## 6. Dinamik hipotezler (geliştirme, 6 lig, test sezonları 2019/20 sonrası)

Kaynak: `results/dynamics_study.json`. Mühürlü sezonlar `devdata.development` ile tüm adımlardan dışlandı.
Her grup "v1 + grup" olarak v1 ile aynı maçlarda karşılaştırıldı (negatif = daha iyi).

| Grup | RPS farkı | %90 aralık | Yorum |
|---|---|---|---|
| Son 3 / 5 / 10 / 20 maç formu | −0,00019 / −0,00009 / −0,00006 / +0,00004 | hepsi 0'ı içeriyor | Güç farkının üzerine ek bilgi yok; kısa pencere biraz daha iyi |
| Rakibe göre düzeltilmiş form (20 maç) | +0,00028 | [+0,00004; +0,00052] | Kötüleştiriyor: Elo ile aynı bilgi, gürültü ekliyor |
| Mekâna özel form | −0,00024 | [−0,00048; −0,00002] | Küçük katkı |
| **İsabetli şut payı (son 10)** | **−0,00086** | **[−0,00129; −0,00044]** | En güçlü sinyal |
| Bitiricilik şansı | −0,00028 | [−0,00039; −0,00016] | Ortalamaya dönüşü yakalıyor |
| İkinci yarı eğilimi, yoğunluk, sezon evresi, motivasyon | ≈ 0 | 0'ı içeriyor | Etkisiz |
| Dinlenme farkı | +0,00022 | [+0,00010; +0,00036] | Kötüleştiriyor (kupa maçları verisi yok; yorgunluk eksik ölçülüyor) |
| Sıralama farkı | +0,00017 | [+0,00006; +0,00029] | Kötüleştiriyor |

## 7. Maç içi dinamikler (StatsBomb 2015/16, 1551 maç; `results/inplay_study.json`)

- Gol zamanlaması: 0–15. dk %12,9 → 75–90. dk %17,9, uzatmalar %6,6; golün %44'ü ilk yarıda. Ligler arası dağılım farkı sınırda (χ² 53,9; sd 28).
- Skor durumu: geride kalan takım kendi ortalamasının ≈1,03–1,04 katı xG üretiyor; öne geçen takım da gol/xG'de yüksek (rakibin açılması). "Öne geçen geri çekilir" hipotezi bu veride net desteklenmedi.
- Kırmızı kart: sayıca eksik takım ×0,59, rakibi ×1,64 xG üretiyor (358 maç).
- İlk oyuncu değişikliği: gerideyken 56., eşitken 58., öndeyken 64. dakika (medyan).
- Gerçek xG: ilk yarı xG farkı → ikinci yarı averajı korelasyonu 0,33; averaj → averaj 0,22; bitiricilik (G−xG) kalıcılığı 0,06.
- Rotasyon: ilk 11'de değişiklik başına xG farkı −0,02 (zayıf; rakip ve kupa yoğunluğuyla karışık).
- **Canlı model yeniden oynatma** (eğitim: sezonun ilk yarısı, test: ikinci yarı, 772 maç): tam model (zaman profili + skor durumu + kırmızı kart) sade modelden 45. dk'da −0,0021 [−0,0036; −0,0007], 60. dk'da −0,0031 [−0,0049; −0,0015], 75. dk'da −0,0022 RPS daha iyi. Kalibrasyon: en olası sonuca verilen ortalama güven ile gerçekleşme farkı ≤ 0,02.

## 8. Oyun stili ve taktik eşleşme (`results/style_study.json`)
Stil farkları güç farkının açıklayamadığı xG farkının yalnızca %3,7'sini açıklıyor (çapraz doğrulama). İleri pres payı farkı sıfırı dışlıyor;
önceden belirlenen taktik etkileşimler (ileri pres × kısa pas, uzun pas × ileri pres) desteklenmedi.

## 9. Model teşhisi (`results/model_diagnostics.json`, 6 lig, 2021/22–2025/26 geliştirme)
- Kalibrasyon iyi: ECE v1 0,013, v6 0,015, v8 adayı 0,015; piyasa 0,021.
- Görüş ayrılığı: v1–v5 ayrılığının en yüksek %20'lik diliminde v5 belirgin biçimde kötü (RPS 0,209 vs v1 0,203); ortalama bu riski büyük ölçüde gideriyor.
- Belirsizlik: en düşük entropi diliminde RPS 0,143 / isabet %72; en yüksekte 0,226 / %41.
- Otomatik hata sınıflandırma: "favori kaybetti" hatalarının en güçlü açıklayıcısı maç SONRASI bilgi (isabetli şut üstünlüğü sonuca ters: 3,75 kat). Maç öncesi bilinen tek güçlü yoğunlaşma: Bundesliga'da beraberlik kaçırma 1,39 kat (aday hipotez).
- Ligler arası: bir ligde kurulan model diğer liglerde neredeyse aynı RPS'i veriyor (farklar çoğunlukla < 0,001) → modelin yapısı genellenebilir; farklar ligin öngörülebilirliğinden geliyor.
- Benzer maç motoru (kNN) v6'dan kötü (+0,00076) → yalnız açıklama aracı.

## 10. Kilitli set E (2025/26, 1752 maç): v8 vs v6
Ön kayıt: `preregistration_multi_E.md` (commit `1297464`). Sonuç: `results/lockbox_multi_E.json`.

| | RPS | log-loss |
|---|---|---|
| v6 | 0,20220 | 0,99285 |
| v8 = ½(v1s + v5) | 0,20155 | 0,99069 |
| Fark (%90 aralık) | −0,00065 [−0,00122; −0,00007] | −0,00216 [−0,00383; −0,00046] |
| Karar | **DAHA İYİ** | **DAHA İYİ** |

- **v8 beş ligde yürürlüğe alındı.** Geliştirmedeki tahmin (−0,00066) kilitli sette neredeyse aynen tekrarlandı.
- Lig bazında: Ligue 1 −0,0013, Premier League −0,0008, Bundesliga −0,0007, La Liga −0,0006, Serie A 0,0000.
- Piyasaya fark 0,0045'ten 0,0038'e indi; hâlâ anlamlı ve pratikte önemli.
- Mühürlü kalan: F (5 lig 2026/27, 657 maç), C (Süper Lig 2026/27, 126 maç).

## 11. Otomatik üretilen aday hipotezin sınanması: lige özgü taban dağılım
Model teşhisi Bundesliga'da beraberlik kaçırmanın 1,39 kat yoğunlaştığını işaretledi. Lig sabit terimleri eklenmiş v1s,
geliştirmede (2021/22 sonrası) genel olarak +0,00014 [−0,00005; +0,00032], Bundesliga'da −0,00015 [−0,00068; +0,00038] RPS verdi
(`results/league_base_study.json`). **Desteklenmedi**; yoğunlaşma büyük olasılıkla çok sayıda kırılımın birlikte taranmasından kaynaklanıyor.
Otomatik hata sınıflandırmanın ürettiği adaylar bu yüzden yalnızca sınanacak hipotez olarak ele alınıyor.

## 12. Aşama 3–4 sonuçları (geliştirme verisi; hiçbiri mühürlü veri kullanmaz)

| Çalışma | Sonuç |
|---|---|
| Dönem geçerliliği (`era_study.json`) | Güncel açık veride (630 maç, çoğu turnuva) gol/xG ≈ 2015/16 (1.08 vs 1.07); maç başı değişiklik 5.8 → 8.2, 90+ gol payı %4.9 → %7.9, kırmızı kartlı maç %23 → %13. 2015 ile eğitilen canlı model güncel maçlarda sade modelden iyi (30. dk −0.0033, 75. dk −0.0023, 85. dk −0.0036), güncel veriyle eğitilenle neredeyse aynı. Lig maçlarında (football-data 2017–2026) gol düzeyi 2.75 → 2.86 arası; yapısal kırılma yok. |
| Oyuncu zekâsı (`player_study.json`) | İlk 11'in önceki maçlardaki gerçek xG+xA'sına göre takım ortalamasından sapması: 2015/16'da hem xG tahmini hem 1X2 RPS'i iyileştirdi (−0.00078 [−0.00139, −0.00016]); güncel sette (150 test maçı) yön aynı, aralık geniş. Savunma katkısı vekili (sahadayken rakip xG) katkı vermedi. Yaklaşan maçlar için kadro verisi kaynağı yok → üretime alınamaz. |
| Takım karakteri (`team_character.json`) | Takıma özgü skor durumu/evre/sayısal durum/rakip gücü biçimleri, sezonun ilk yarısından öğrenilince ikinci yarıda gol ve xG tahminini kötüleştirdi (BH q<0.05). Yarım sezon, takıma özgü biçimi ayırt etmeye yetmiyor. |
| Canlı yeniden oynatma (`live_replay.json`) | Son 5/10/15 dk xG farkı, pres payı, şut kalitesi, değişiklik farkı eklenince ayırt edilemedi (2015 2. yarı ve güncel set). Maç öncesi beklentiye göre gerçekleşen xG sapmasının katsayısı pozitif (0.15/xG) ama toplam katkı ölçülemeyecek kadar küçük. |
| Maç içi benzer durum (`inplay_similarity.json`) | Aynı skor ve kart durumundaki en yakın 200 tarihsel durum canlı modelden kötü (+0.0032); açıklama amaçlı. |
| Hata araştırması (`error_research.json`) | En kötü %20 tahminin %44'ü doğal belirsizlik (gerçekleşen sonuca ≥%20 verilmişti), %21 olağan dışı olay, %14 açıklanamadı. Model–piyasa ayrışması başarısızlıkta 4.1 kat sık; başarısızlıkların %83'ünde piyasa da yanıldı. 30+ özellikte BH sonrası sistematik yanılgı yok. |
| Seçenek türleri (`selection_validation.json`, 21 lig) | Maç sonucu, çifte şans, ilk yarı sonucu, takım golleri doğrulandı. Toplam gol alt/üst, KG, yarı gol, korner, kart lig sıklığından iyi değil → bültende olasılık yok. Skor: Poisson, Dixon–Coles'tan iyi (log-loss farkı +0.0012); birinci skor isabeti %12.5, ilk üç kapsama %33. |

## 13. Toplam gol kalibrasyonu (v5g) — ön kayıtlı onay testi
v5 λ'larından türetilen toplam gol olasılıkları fazla uçtaydı (%74 dendiğinde %68). λ toplamını önceki sezon lig ortalamasına w=0.5 ile büzmek (w yalnız 2022/23'te seçildi) 2023/24–2024/25'te kalibrasyonu düzeltti. Hipotez bu sezonların gözleminden doğduğu için, hiç kullanılmamış 15 ligin 2025/26 sezonunda (5036 maç) ön kayıtlı tek seferlik test yapıldı: 0,5/1,5/2,5/3,5 üst, İY 1,5 üst, 2Y 1,5 üst lig sıklığından anlamlı iyi ve ECE ≤ 0.03 → bültene alındı. 4,5 üst, KG, İY 0,5, 2Y 0,5 doğrulanmadı → gösterilmiyor. Not: skor dağılımı ve takım golleri doğrulandıkları ham v5 λ'larıyla hesaplanır; toplam gol türleri kalibre λ ile — iki ailenin olasılıkları bu nedenle birebir aynı dağılımdan gelmez.

## 14. Kör test özeti 12–14 Aralık (`research/daily_tests/SUMMARY_2026-12-12_2026-12-14.md`)

Sabitlenmiş tahminler değiştirilmeden yeniden değerlendirildi (SHA-256 eşleşti). Maç önü kayıt ile sonradan üretilmiş kör tahmin ayrı.

| | Maç önü kayıt | Sonradan kör |
|---|---|---|
| Model tahminleri (isabet / beklenen) | 623: %69,7 / %68,0 | 918: %66,7 / %67,0 |
| Oranlı ana liste | 117: %54,7 / %51,1 | 192: %50,0 / %50,7 |
| 1X2 RPS model / piyasa | 0,2011 / 0,2064 (58 maç; fark −0,0053, %95 [−0,021, +0,010]) | 0,2089 / 0,1964 (87 maç; fark +0,0125, %95 [+0,004, +0,021]) |
| Maç sonu skoru: ilk skor / ilk üç | %7,6 / %22,7 (beklenen %12,2 / %32,8) | %8,2 / %33,7 (beklenen %12,1 / %32,2) |

- Olasılıklar genel olarak kalibre; ama tek tek dilimlerde sapmalar örneklem gürültüsü düzeyinde.
- Model piyasadan 7 puandan fazla iyimserken (51 tahmin) model %57,5, piyasa %46,8, gerçekleşen %43,1: H17/H20 ile uyumlu.
- Skor tahmininde ilk skor isabeti beklentinin altında (164 maçta %7,9 / beklenen %12,1); izlenecek, model değiştirilmedi.
- Üç günlük veri model değişikliği için yetersiz; hiçbir parametre değiştirilmedi.

## 15. Avrupa kupaları: ligler arası güç modeli (`research/euro_crossleague.py`, ön kayıtlı)

Veri: openfootball (kamu malı) ŞL 2016/17–2025/26, AL/KL 2020/21–2024/25 = 2763 maç; 11 üst ligin 31.914 maçı (mühürlü 2026/27 hariç).

| Model | Geliştirme RPS (2018/19–2022/23, 1386) | Bağımsız test RPS (2023/24–2025/26, 1127) |
|---|---|---|
| M0 taban oranlar | 0,2345 | 0,2330 |
| M1 ülke gücü | 0,2101 | 0,2148 |
| M2 lig içi güç + ülke gücü | 0,2017 | **0,2066** |
| M3 M2 + takıma özgü Avrupa düzeltmesi | 0,2003 | 0,2069 |

- **H23 doğrulandı:** lig içi güç Avrupa sonuçlarına yansıyor (M2−M1 −0,0082, %95 [−0,0126, −0,0038], üç sezonda da). Pratik olarak da anlamlı (eşik 0,003).
- Geliştirme verisinde lig içi 100 Elo puanı fark, beklenen puanı ~0,11 artırıyor (korelasyon 0,22).
- **H24 belirsiz:** takıma özgü Avrupa düzeltmesi testte fayda göstermedi (geliştirmedeki küçük kazanç aşırı uyumdu).
- **Kalibrasyon sorunu:** M2 ev sahibi galibiyetini testte düşük tahmin ediyor (ör. %14 verilenler %23, %31 verilenler %38 gerçekleşti). Ev avantajı/beraberlik eşiği geliştirme verisinde ayarlandı; testten sonra değiştirilmedi. Gölge kayıtta izlenecek.
- Ülke güçleri (M2, Elo puanı, son): İngiltere en güçlü; Türkiye, İskoçya, Yunanistan kıta ortalamasının altında.
- Piyasa oranı olmadığı için piyasa karşılaştırması yapılamadı. Aktif tahmin üretilmiyor.

## 16. Haftalık hata araştırması — 14 Aralık 2026 (kör test 12–14 Ara; sınama yalnızca geliştirme verisinde)

### Haftanın kör test sonuçları (`prospective-log`: `bulletin/daily_tests.json`, `error_scan.json`)
Değerlendirilen günler: 12 Ara (79/103 maç sonuçlandı; 4 maç önü + 75 sonradan üretilmiş kör tahmin) ve 13 Ara (41/54, hepsi maç önü).
14 Ara'nın 9 maçı henüz oynanmadı. Kayıt bu hafta başladığı için "son 7 gün" fiilen 2 gündür.

| Ölçüt | 12 Ara | 13 Ara | Toplam |
|---|---|---|---|
| Öne çıkan tahminler: isabet (ort. olasılık) | %69,7 (69,6) | %72,6 (70,1) | %70,7 (n=1028) |
| Brier / log-loss | 0,183 / 0,542 | 0,182 / 0,542 | 0,183 / 0,542 |
| Oranlı tercihler (ana liste, oran ≥1,50): isabet (ort. olasılık) | %40,3 (39,7), n=385 | %38,7 (38,8), n=194 | %39,7 (39,4), n=579 |
| 1X2 RPS model / piyasa | 0,2138 / 0,2008 (n=72) | 0,2141 / 0,2092 (n=37) | 0,2139 / 0,2037 |
| 1X2 log-loss model / piyasa | 1,005 / 0,968 | 1,047 / 1,031 | 1,019 / 0,990 |
| Skor: birinci skor isabeti (beklenen) | %6,3 (12,0) | %9,8 (12,4) | %7,5 (≈12) |
| Skor: ilk üç kapsama (beklenen) | %34,2 (32,1) | %19,5 (32,9) | %29,2 (≈32) |
| Kuponlar | 15'lik tutmadı; 3 ve 5'lik bekliyor (Porto–Estrela sonucu yok) | 3/3 tutmadı | sonuçlanan 4/4 tutmadı |

- Kalibrasyon genel olarak iyi (öne çıkan tahminlerde ortalama olasılık ≈ isabet). Oranlı liste ortalamada kalibre ama
  oran 2,2–3 diliminde model %41 derken gerçekleşme %29 (n=42) — tam olarak piyasadan iyimser seçeneklerin bulunduğu dilim.
- Model piyasanın 1X2'de ≈0,010 RPS gerisinde (geliştirmedeki ≈0,005'ten büyük; iki günlük veri, yüksek gürültü).

### Hata incelemeleri ve sistematik tarama
- Sistematik tarama (1028 tahmin, BH q<0,10): **"model piyasadan >5 puan iyimser" (n=64): model %57,6, gerçekleşme %39,1, q=0,066**
  — ikinci kez işaretlendi (H17). Yunanistan Super League'de model fazla temkinli (n=49, q=0,092; tek lig, küçük örneklem; hipotez yazılmadı).
- 205 + 96 başarısız tahminin ana nedeni: açıklanamadı (istatistik bekleniyor) 263, model–piyasa ayrışması 21, form değişimi 17.
  football-data.co.uk sezon dosyaları en son 7–9 Aralık'ta güncellendi; 12–13 Aralık maçlarının şut/kart/kapanış oranı henüz
  yayımlanmadığı için isabetli şut farkı, kırmızı kart ve kapanış oranı hareketi **incelenemedi; neden uydurulmadı**.
- Oranlı tercihlerdeki büyük yanılgılar:
  - "Kazanır" denip ağır yenilen: Luton–Wigan 1-3 (MS 1 %63, oran 1,46; Wigan son 5 maçta 1,8 puan/maç, sezon 1,1),
    Hoffenheim–Bayern 3-1 (MS 2 %67, piyasa %54: model–piyasa ayrışması), Mainz–Freiburg 1-4 (MS 1 %38; açıklanamadı),
    Groningen–Feyenoord 6-5 (MS 2 %54; Feyenoord son 5 maçta 0,4 puan/maç).
  - "2,5 Üst" denip golsüz/tek gollü: Liverpool–Leeds 0-0 (%53), Willem II–Den Haag 0-0 (%60), Utrecht–Sittard 1-0 (%60),
    Brest–Troyes 0-1 (%56) — hepsi açıklanamadı (istatistik yok).
  - Tekrarlayan örüntü: ayrıntılı incelenen 80 hatadan model–piyasa ayrışması kanıtı taşıyan 16'sının 10'u, modelin piyasadan
    belirgin biçimde daha "alt" gördüğü (2,5 Alt) ve 3+ gol çıkan maçlar (Exeter–Rochdale 3-2, QPR–Watford 3-2, Anderlecht–Charleroi 3-0, Lazio–Roma 2-1 …).
  - "Form değişimi" etiketi (17): kısa dönem form geliştirmede güç farkının üzerine bilgi katmıyor (§6); yeni hipotez yazılmadı.

### Sınanan hipotezler (`research/weekly_table.py`, `research/weekly_hypotheses.py` → `results/weekly_2026_12_14.json`)
Geliştirme verisi: 21 lig, 2021/22–2024/25 (28.938 maç; değerlendirme 2022/23–2024/25, 21.623 maç). Mühürlü sezonlar indirilmedi.
Her ayar yalnızca değerlendirilen sezondan önceki sezonlarda seçildi (kayan başlangıç). 11 birincil test, Benjamini–Hochberg.
Karar kuralı sonuçlardan önce yazıldı: q<0,05 + 3/3 sezon + ≥2/3 lig grubu + pratik büyüklük (RPS ≥0,0005 / log-loss ≥0,001).

| Hipotez | Sonuç (fark = aday − karşılaştırılan; negatif = iyi) | BH q | Sezonlar / gruplar | Pratik | Karar |
|---|---|---|---|---|---|
| **H20a** model piyasadan >5 puan iyimserken fazla iyimser | 1X2 (9.314 seçenek): model 0,428, piyasa 0,344, gerçekleşme 0,337 → p−y +0,091 [0,084; 0,097]. Alt/üst (6.899): model 0,526, piyasa 0,446, gerçekleşme 0,426 | <0,001 | 3/3, 3/3 | Modelin "haklı çıktığı pay" negatif (−0,09 / −0,25): bu durumlarda piyasa haklı | **Destekleniyor** |
| **H20b** model + piyasa log-doğrusal karışımı | Önceki sezonlarda seçilen model ağırlığı **her sezonda 0** (ağırlık arttıkça tekdüze kötüleşiyor). Karışım = piyasa: 1X2 RPS 0,2070 → 0,2023 (−0,0047), alt/üst log-loss 0,6838 → 0,6752 (−0,0086) | <0,001 | 3/3, 3/3 (21/21 lig) | Büyük ama kazanım tamamen piyasadan; model piyasaya bilgi eklemiyor | Z5: tarihsel kilitli sette sınanamaz → ileriye dönük denetim |
| **H21** v5g büzme hedefi: sezon içi lig ortalaması (k=100) | 2,5 alt/üst log-loss −0,00113 [−0,00164; −0,00063]; piyasaya hâlâ +0,0075 | <0,001 | 3/3 sezon; 3/3 grup (beş büyük −0,00016, ikinci ligler −0,0015, diğer −0,0013); 12/21 lig | Eşikte (0,001) | Kuralı sağladı → **gölge model** (mühürlü set açılmadı, aşağıya bkz.) |
| H21 (H18) Aralık'ta v5g golü düşük tahmin ediyor | Aralık p−y −0,013 [−0,027; +0,004]; sezonlar +0,011 / −0,026 / −0,011 | 0,196 | tutarsız | — | **Desteklenmedi** (en büyük sapma Mayıs: −0,066) |
| H22 M1 mekâna özel toplam gol | −0,00067 [−0,00091; −0,00041] (yeniden kalibre v5g'ye göre) | <0,001 | 3/3, 3/3; 14/21 lig | < 0,001 eşiği | Anlamlı ama pratik eşiğin altında → aktif değil |
| H22 M2 son 5 maç toplam golü | −0,00017 [−0,00030; −0,00004] | 0,043 | 3/3, 3/3 | çok küçük | Aktif değil |
| H22 M3 ikisi birlikte | −0,00066 (bilgi neredeyse tamamen mekândan) | <0,001 | 3/3, 3/3 | < 0,001 | Aktif değil |
| (kontrol) M0 yalnız yeniden kalibrasyon − v5g | +0,00010 [−0,00024; +0,00043] | — | 1/3 | — | v5g kalibrasyonu zaten yeterli |

**Mühürlü setler açılmadı.** H21'in etkisi beş büyük ligde ≈0 olduğundan F (beş lig, 657 maç) ve C (Süper Lig, 126 maç)
bu adayı ayırt edemez; etkinin olduğu liglerde kalan tek kullanılmamış veri 2026/27'dir ve H18/H19c bu sezonun gollü
görünümünden türetildiği için o veriyle doğrulama yanlı olur. H20 piyasa girdisi kullandığından (Z5) tarihsel sette sınanamaz.
Her ikisi için ileriye dönük ön kayıt: `research/preregistration_H21_shadow.md`. H21 gölge olasılıkları 15 Aralık'tan itibaren
bülten ve günlük kesitlerde `gölge` alanında kaydediliyor; aktif model değişmedi.

**Ders:** Kör testteki en büyük ve tekrarlayan hata türü ("değer" görünen, piyasadan iyimser tercihler) geliştirme verisinde
çok güçlü biçimde doğrulandı: model piyasadan >5 puan ayrıştığında gerçekleşme piyasaya, hatta biraz altına düşüyor. Model
mevcut haliyle kapanış öncesi piyasaya hiçbir bilgi eklemiyor; oranlı listede piyasadan iyimser olmak bir "değer" işareti değil,
modelin hata işaretidir.
