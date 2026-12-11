# Ön kayıt — Beş lig, kilitli set D

Bu belge, kilitli set D açılmadan **önce** yazılmış ve commit'lenmiştir. Açılıştan sonra değiştirilmez;
sonuçlar `results/lockbox_multi_D.json` dosyasına yazılır.

## Neden bu çalışma
Süper Lig kilitli set B (306 maç), 0,001–0,002 RPS düzeyindeki farkları ayırt edemedi (%90 aralığın yarı
genişliği ≈ 0,004). Daha büyük bir kilitli setle karar verebilmek için aynı yöntem beş lige uygulanıyor.

## Veri
- football-data.co.uk: Premier League (E0), La Liga (SP1), Serie A (I1), Bundesliga (D1), Ligue 1 (F1).
- Oranların kayıt zamanı yok → oranlar model girdisi değil, yalnızca referans.
- Saat dilimi bilinmiyor → sonuç ertesi günden itibaren girdi.

## Bölünme
| Rol | Sezonlar |
|---|---|
| Geliştirme (eğitim + doğrulama) | 2017/18 – 2022/23 |
| **Kilitli set D** (`mühür:2123a729d99a4f1e`, 3504 maç) | **2023/24 + 2024/25** |
| Kilitli set E (mühürlü) | 2025/26 |
| Kilitli set F (mühürlü) | 2026/27, 7 Aralık 2026'ya kadar |

## Karşılaştırma
- Yürürlükteki sürüm: **v1** (Elo güç farkı + lojistik). Ağırlıklar 2017/18 – 2022/23 ile öğrenilir.
- Aday: **v6** = ½ (v1 + v5).
  - v5 = v4 (zaman ağırlıklı Poisson, ξ = 0,0015, ceza = 2) + seyircisiz dönem (08.03.2020–30.06.2021,
    yaklaşık) için ayrı ev avantajı terimi + yükselen takımın düşen takımların ortalamasına çekilmesi.
  - Ağırlık ayarı yoktur (eşit ortalama). v5'e ayar eklenmedi.
- Geliştirme aşamasında görülenler (beş lig, ortalama − v1 RPS farkı, %90 aralık):
  2020/21: −0,0011 [−0,0020; −0,0002] · 2021/22: −0,0018 [−0,0026; −0,0009] · 2022/23: +0,0005 [−0,0003; +0,0014].
  v5 ve ortalama tasarımı bu sezonlar incelenerek yapıldı; bu sonuçlar iyimser yanlıdır.

## Karar kuralı (açılıştan önce sabitlendi)
- Birincil ölçü RPS, tolerans payı **0,002**. İkincil ölçü log-loss, tolerans payı **0,010**.
- Tek yönlü %95 sınırlar; hafta bloklu eşleştirilmiş bootstrap (4000 tekrar, tohum 0).
- v6, **yalnızca birincil ölçüde "DAHA İYİ"** çıkarsa yürürlüğe alınır. Diğer tüm sonuçlarda v1 yürürlükte kalır.
- "BELİRSİZ" sonucu "fark yok" diye yorumlanmaz.
- Beklenen güç: %90 aralığın yarı genişliği ≈ 0,0006–0,0009.

## İkincil, karar vermeyen raporlar
- Lig bazında v6 − v1 farkı (betimleyici; çoklu karşılaştırma nedeniyle karar için kullanılmaz).
- Kapanış öncesi ve kapanış piyasasına göre fark.
