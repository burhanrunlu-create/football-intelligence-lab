# Ön kayıt — İleriye dönük (gölge) karşılaştırmalar

Bu belge, karşılaştırılacak tahminlerin hiçbiri sonuçlanmadan **önce** yazılmış ve commit'lenmiştir.
Gölge tahminler 2026-12-12'den itibaren `prospective-log` dalında `shadow_<lig>.csv` dosyalarına kaydedilir.

## Neden
- Süper Lig kilitli set C yalnız 126 maç: v8 − v1 farkını ayırt etmeye yetmez.
- İkinci liglerde (E1, SP2, I2, D2, F2) hiçbir sürüm sınanmadı; v1 varsayılan olarak kullanılıyor.
- İleriye dönük günlük, gerçek zaman damgalı ve sonradan değiştirilemeyen tahminlerle sızıntısız bir test sağlar.

## Karşılaştırmalar
| No | Kapsam | Yürürlükteki | Aday | Ara nokta (ilk ulaşılan çalıştırma) |
|---|---|---|---|---|
| G1 | Süper Lig | v1 | v8 | ortak sonuçlanmış 300 maç |
| G2 | Beş ikinci lig birlikte | v1 | v8 | ortak sonuçlanmış 1000 maç |

- Her iki sürümün tahmini aynı çalıştırmada, aynı veriyle, maçtan önce kaydedilir; yalnızca **ilk** kayıt geçerlidir.
- Hükmen ve ertelenip sezon içinde oynanmayan maçlar dışlanır.
- Ara noktadan önce farka bakılarak sürüm değiştirilmez; özetlerdeki gölge farkı betimleyicidir.

## Karar kuralı (sabit)
- Birincil ölçü RPS, tolerans payı 0,002; ikincil log-loss, 0,010. Tek yönlü %95; hafta bloklu eşleştirilmiş bootstrap
  (4000 tekrar, tohum 0).
- Aday, **yalnızca RPS'te "DAHA İYİ"** çıkarsa ilgili ligde yürürlüğe alınır; aksi halde yürürlükteki sürüm kalır.
- Her karşılaştırma yalnızca bir kez, ara noktada yapılır. Aynı maçlar başka bir sürüm karşılaştırmasında kullanılmaz.
