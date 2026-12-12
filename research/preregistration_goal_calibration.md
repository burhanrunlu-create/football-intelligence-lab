# Ön kayıt — toplam gol kalibrasyonu (v5g) onay testi

Tarih: 2026-12-12 (test çalıştırılmadan önce yazıldı ve gönderildi)

**Neden:** `selection_validation.json` toplam gol olasılıklarının fazla uçta olduğunu gösterdi. Düzeltme
(λ_top' = w·λ_top + (1−w)·L) için w = 0.5, yalnızca 2022/23 sezonunda seçildi; 2023/24–2024/25'te doğrulandı
(`goal_calibration_study.json`). Ancak hipotez bu sezonların gözleminden doğduğu için tam bağımsız sayılmaz.

**Onay seti:** Kilitli seti olmayan 15 ligin 2025/26 sezonu (E2, E3, SC0–SC3, B1, N1, P1, G1, E1, SP2, I2, D2, F2).
Bu sezon hiçbir gol/seçenek analizinde kullanılmadı. Beş büyük lig ve Süper Lig dışarıda (kilitli set kuralı).

**Sabit:** w = 0.5; L = önceki sezon lig maç başı golü; ilk yarı payı önceki sezonlardan. Hiçbir ayar yapılmaz.

**Karar kuralı (tür başına, Üst ve Alt birlikte):** log-loss, aynı ligin 2025/26 öncesi son sezonundaki sıklığa göre
anlamlı iyi (bootstrap %95 aralığın üst ucu < 0, lig-hafta blokları) VE ECE ≤ 0.03 → "doğrulandı".
Türler: 0,5 / 1,5 / 2,5 / 3,5 / 4,5 Üst, İY 0,5 / 1,5 Üst, 2Y 0,5 / 1,5 Üst, KG Var.
Çoklu karşılaştırma: 10 tür için Bonferroni yerine aralık ölçütü korunur; sonuç tablosu türlerin tamamıyla raporlanır.
Bu set bir kez açılır; sonuç ne olursa olsun bu düzeltme için tekrar kullanılmaz.
