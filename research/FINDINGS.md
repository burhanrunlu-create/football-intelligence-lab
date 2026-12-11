# Bulgular — Süper Lig (gerçek veri)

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
2. ~~İleriye dönük günlük~~ → `forward.yml` ile her gün çalışıyor (`prospective-log` dalı).
3. Kayıt zamanı olan bir oran kaynağı bulunursa H4'ü (oran girdisinin katkısı) test etmek. İleriye dönük günlükteki `odds_known_by` alanı bu verinin kendisini biriktiriyor.
4. Kilitli setlerin gücünü artırmak: aynı yöntemi başka liglere (ör. Premier League, La Liga) uygulayıp ligler arası birleşik kilitli setler kurmak.
