# Ön kayıt — Beş lig, kilitli set E

Bu belge, kilitli set E açılmadan **önce** yazılmış ve commit'lenmiştir. Açılıştan sonra değiştirilmez;
sonuçlar `results/lockbox_multi_E.json` dosyasına yazılır.

## Neden bu çalışma
Geliştirme verisinde (`research/model_diagnostics.py`, mühürlü sezonlar `devdata.development` ile dışlandı),
isabetli şut payı ve bitiricilik şansı eklenmiş güç modeli (v1s) ile v5'in ortalaması (v8), yürürlükteki
v6'dan tutarlı biçimde daha iyiydi:

| Geliştirme sezonu | v8 − v6 RPS | %90 aralık |
|---|---|---|
| 2021/22 | −0,00068 | [−0,00118; −0,00023] |
| 2022/23 | −0,00066 | [−0,00110; −0,00022] |
| 2023/24 | −0,00056 | [−0,00101; −0,00012] |
| 2024/25 | −0,00066 | [−0,00127; −0,00002] |
| Toplam (6 lig) | −0,00066 | [−0,00089; −0,00041] |

Lig bazında: altı ligin altısında da yön aynı. Ayrıca StatsBomb 2015/16 verisinde gerçek xG farkının gelecekteki
averajı averajın kendisinden daha iyi öngördüğü, bitiricilik şansının ise kalıcı olmadığı görüldü
(`results/inplay_study.json`). Bu iki bulgu aynı mekanizmayı destekliyor. Geliştirmede birçok özellik grubu
denendiği için (`results/dynamics_study.json`) seçim yanlılığı vardır; geliştirme farkı iyimser kabul edilmelidir.

## Veri
- football-data.co.uk: E0, SP1, I1, D1, F1. İsabetli şut (HST/AST) maç sonrası istatistiktir; yalnızca GEÇMİŞ
  maçlardan (son 10 maç) türetilir, aynı maçın girdisi olmaz.
- Oranlar model girdisi değildir (kayıt zamanı yok), yalnızca referans.

## Bölünme
| Rol | Sezonlar |
|---|---|
| Eğitim | 2017/18 – 2024/25 (açılmış D dahil; protokol madde 3) |
| **Kilitli set E** (`mühür:1fe709e5cc8d1d10`, 1752 maç) | **2025/26** |
| Kilitli set F (mühürlü kalır, bu değerlendirmede hesaplamaya girmez) | 2026/27 |

## Karşılaştırma
- Yürürlükteki sürüm: **v6** = ½(v1 + v5), tanımı değişmeden; v1 ağırlıkları 2017/18–2024/25 ile öğrenilir.
- Aday: **v8** = ½(v1s + v5). v1s = lojistik model; girdiler: güç farkı (Elo), son 10 maçın isabetli şut payı
  farkı, son 10 maçın bitiricilik şansı farkı (gol − lig dönüşüm oranı × isabetli şut, atılan ve yenen).
  Ağırlıklar 2017/18–2024/25 ile öğrenilir. v5 her iki sürümde aynıdır; fark yalnızca güç bileşenindedir.
- Tanımlar `futbol_lab/versions.py` (`v1s`, `v8`) ve `futbol_lab/dynamics.py` içinde bu commit'te sabitlenmiştir.

## Karar kuralı (açılıştan önce sabitlendi)
- Birincil ölçü RPS, tolerans payı **0,002**. İkincil ölçü log-loss, tolerans payı **0,010**.
- Tek yönlü %95 sınırlar; hafta bloklu eşleştirilmiş bootstrap (4000 tekrar, tohum 0).
- v8, **yalnızca birincil ölçüde "DAHA İYİ"** çıkarsa beş ligde yürürlüğe alınır. Diğer tüm sonuçlarda v6 kalır.
- "BELİRSİZ" ya da "KÖTÜLEŞME YOK" sonucu, v8'in daha iyi olduğu anlamına gelmez.
- Süper Lig bu değerlendirmenin kapsamında değildir; orada v1 yürürlükte kalır.
- Beklenen güç: %90 aralığın yarı genişliği ≈ 0,0006. Geliştirme farkı doğru olsa bile "DAHA İYİ" çıkma
  olasılığı yaklaşık yarı yarıyadır; iyimser yanlılık hesaba katılınca daha düşüktür.

## İkincil, karar vermeyen raporlar
- Lig bazında v8 − v6 farkı (betimleyici).
- Kapanış öncesi piyasaya göre fark.
