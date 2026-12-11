# Ön kayıt — Süper Lig, kilitli set A

Bu belge, kilitli set açılmadan **önce** yazılmış ve commit'lenmiştir. Açılıştan sonra değiştirilmez;
sonuçlar ayrı bir dosyaya (`results/lockbox_t1_A.json`) yazılır. Git geçmişi sıralamanın kanıtıdır.

## Veri
- Kaynak: football-data.co.uk, Süper Lig (T1), 2017/18 – 2026/27.
- Hükmen sonuçlar (2022/23'te 29 maç; çıkarım kuralı `sources/football_data.py`) eğitime ve değerlendirmeye alınmaz.
- Oranların kayıt zamanı kaynakta yok → `odds_known_at` boş; oranlar **model girdisi değildir**,
  yalnızca değerlendirmede piyasa referansıdır.
- Başlama saatinin saat dilimi bilinmiyor → bir maçın sonucu ancak ertesi günden itibaren girdi olur.

## Bölünme
| Rol | Sezonlar | Not |
|---|---|---|
| Eğitim (ayar aşaması) | 2017/18 – 2021/22 | |
| Doğrulama (ayar aşaması, tekrar kullanılabilir) | 2022/23 | v3 ayarları burada seçildi |
| Eğitim (kilitli set değerlendirmesi) | 2017/18 – 2022/23 | Ayarlar sabit, yalnızca ağırlıklar yeniden öğrenilir |
| **Kilitli set A** | **2023/24 + 2024/25** | Bu ön kayıtla **bir kez** açılır |
| Kilitli set B | 2025/26 | Mühürlü; sonraki sürüm (v4) için |
| İleriye dönük test | 2026/27 (devam eden) | Maçtan önce kaydedilen tahminlerle |

## Birincil soru ve karar kuralı
- Yürürlükteki sürüm: **v1** (güç farkı, varsayılan Elo: K=20, ev 60, sezon geçişi yok, yükselen takım 1500).
- Aday sürüm: **v3** (güç farkı; K=15, ev 80, sezon geçişinde güç korunur, yükselen takım = önceki sezon düşenlerin son ortalaması).
- Birincil ölçü: RPS. Tolerans payı **0.002**. İkincil: log-loss, tolerans payı **0.010**.
- Tek yönlü %95 sınırlar, hafta bloklu eşleştirilmiş bootstrap (4000 tekrar, tohum 0).
- Karar `evaluation.compare` kurallarıyla verilir. **"BELİRSİZ" sonucu "kötüleşme yok" diye yorumlanmayacaktır.**
- v3, yalnızca birincil ölçüde "DAHA İYİ" veya "KÖTÜLEŞME YOK (pay içinde)" çıkarsa yürürlüğe alınır.

## İkincil, karar vermeyen raporlar
- v3 ve v1'in kapanış öncesi ve kapanış piyasa olasılıklarına göre RPS farkı.

## Geliştirme aşamasında görülenler (açılıştan önce)
- Doğrulama RPS: v1 0.20840, v3 0.20725, v2 (form ekli) 0.20986, kapanış öncesi piyasa 0.20002 (n=313).
- 108 ayar denendi (`results/develop_t1.json`); seçilen ayarın doğrulama sonucu iyimser yanlıdır.
