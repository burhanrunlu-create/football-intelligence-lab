# Ön kayıt — Süper Lig, kilitli set B

Bu belge, kilitli set B açılmadan **önce** yazılmış ve commit'lenmiştir. Açılıştan sonra değiştirilmez;
sonuçlar `results/lockbox_t1_B.json` dosyasına yazılır.

## Kilitli set
- **B = 2025/26 sezonu, sahada oynanan 306 maç** (defterdeki mühür: `mühür:f631739199d61c39`).
- Kilitli set A (2023/24 + 2024/25) daha önce açıldı; artık yalnızca eğitim verisi olarak kullanılabilir.
- Kilitli set C (2026/27'nin ilk 126 maçı) mühürlü kalır, bu değerlendirmede kullanılmaz.

## Karşılaştırma
- Yürürlükteki sürüm: **v1** (Elo güç farkı + lojistik). Ağırlıkları 2017/18 – 2024/25 ile öğrenilir.
- Aday: **v4** (gol sayısına dayalı Poisson; ξ = 0,0015, ceza = 2, ρ = 0). Her maç günü, o günden önce
  sonucu bilinen maçlarla yeniden kurulur. Ayarlar sabittir.
- v4 ayarları yalnızca 2022/23 doğrulama sezonunda, önceden sınırlanmış 12 ayar arasından seçildi
  (`results/develop_v4_t1.json`). Doğrulama RPS: v4 0,20769; v1 0,20840; kapanış öncesi piyasa 0,20002 (n=313).

## Karar kuralı (açılıştan önce sabitlendi)
- Birincil ölçü RPS, tolerans payı **0,002**. İkincil ölçü log-loss, tolerans payı **0,010**.
- Tek yönlü %95 sınırlar; hafta bloklu eşleştirilmiş bootstrap (4000 tekrar, tohum 0).
- v4, **yalnızca birincil ölçüde "DAHA İYİ"** çıkarsa yürürlüğe alınır.
- "KÖTÜLEŞME YOK (pay içinde)" çıkarsa v4 yürürlüğe alınmaz. Gerekçe: daha karmaşık bir model ancak
  kanıtlanmış bir üstünlükle tercih edilir.
- "BELİRSİZ" çıkarsa sonuç "fark yok" diye yorumlanmaz. v1 yürürlükte kalır ve B bir daha kullanılmaz.
- Güç uyarısı (açılıştan önce): 306 maçla RPS farkının %90 aralığının yarı genişliği muhtemelen
  ≈ 0,002–0,003 olacak. Bu yüzden 0,001 düzeyindeki gerçek farklar bu setle ayırt edilemeyebilir.

## İkincil, karar vermeyen raporlar
- v1 ve v4'ün kapanış öncesi ve kapanış piyasasına göre RPS farkı.
