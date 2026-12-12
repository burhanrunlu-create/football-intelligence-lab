# Proje durumu

Son güncelleme: 2026-12-12 · Dal: `claude/zealous-cori-5okand` → testler + tarayıcı testi geçince `main` → GitHub Pages.
Bu dosya her aşama sonunda güncellenir; oturum kesilirse iş buradan sürdürülür.

Sınıflar: ✅ tamamlandı · 🟡 kısmen · ⬜ geliştirilmedi · ⏳ veri nedeniyle beklemede

## 1. Temel kurallar (Z1–Z9)

| No | Gereksinim | Durum | Kanıt |
|---|---|---|---|
| Z1 | Kilitli set tek kullanımlık, örtüşme reddi | ✅ | `LockboxRegistry`, testler |
| Z2 | "Anlamlı kötüleşme yok" ≠ "kötüleşme yok"; tolerans paylı karar | ✅ | `evaluation.compare` |
| Z3 | Anomali: yakalama + yanlış alarm + kesinlik, bağımsız yarı | ✅ | `anomaly_t1.json` |
| Z4 | Kritik hata puandan bağımsız tahmini durdurur | ✅ | `gate.prediction_gate` |
| Z5 | known_at uydurulmaz | ✅ | `odds_known_at=None`, testler |
| Z6 | Özellikler yalnız önceden bilinen sonuçlardan | ✅ | `features`, `dynamics`, sızıntı testleri |
| Z7 | Tarayıcıdan kurulum/kullanım | ✅ | GitHub Pages + Pyodide, CI tarayıcı testi |
| Z8 | Ön kayıt + mühürlü setler | ✅ | `preregistration_*.md` |
| Z9 | İleriye dönük günlükte ilk tahmin değişmez | ✅ | `forward_t1.py` |
| Z10 | Mühürlü veri normalizasyon, özellik seçimi ve eşik belirlemeye sızmaz | ✅ | `research/devdata.py` (mühürlü sezonun tamamı + sonrası dışlanır), `test_development_excludes_sealed_seasons` |

## 2. Araştırma alanları (hepsi sınanacak hipotezdir, kabul edilmiş kural değil)

| Alan | Durum | Veri | Sonuç / not |
|---|---|---|---|
| Rakip gücüne göre düzeltilmiş performans | 🟡 | football-data | `dynamics.adj_*`: Elo beklentisine göre düzeltilmiş averaj. Geliştirmede v1'e katkısı yok (pencere uzadıkça kötüleşiyor; güç farkıyla aynı bilgiyi taşıyor) |
| Son 3/5/10/20 maç ve koşullar | 🟡 | football-data | `dynamics_study.json`: hiçbir pencere v1'e anlamlı katkı vermiyor (en iyisi 3 maç, −0,0002, aralık 0'ı içeriyor); koşul kırılımları dosyada |
| İç saha / deplasman performansı | 🟡 | football-data | Mekâna özel form: −0,00024 [−0,00048; −0,00002] (küçük) |
| Gerçek xG, xGA ve skor farkı | 🟡 | StatsBomb 2015/16 (gerçek xG); football-data'da isabetli şut (xG değil, vekil) | İsabetli şut payı: −0,00086 [−0,00129; −0,00044], bitiricilik şansı: −0,00028. Gerçek xG analizi sırada |
| Hücum ve savunmanın ayrı modellenmesi | ✅ | football-data | v4/v5 Poisson (ayrı hücum/savunma); v6 = ½(v1+v5) beş ligde yürürlükte |
| Oyuncu, kadro, sakatlık, ceza, rotasyon | ⏳ | Sakatlık/ceza verisi erişilebilir kaynakta yok. StatsBomb 2015/16 ilk 11'leri var → rotasyon analizi sırada | |
| Dinlenme, fikstür yoğunluğu, yorgunluk | 🟡 | football-data (yalnız lig maçları; kupa ve Avrupa maçları yok) | Dinlenme farkı tahmini kötüleştirdi (+0,00022); yoğunluk etkisiz. Kupa maçları olmadan yorgunluk eksik ölçülüyor |
| Oyun karakteristikleri, taktik eşleşme | ⬜ | StatsBomb 2015/16 olay verisi (pas, pres) | Sırada |
| Puan durumu, şampiyonluk, Avrupa, küme düşme | 🟡 | football-data | Motivasyon bayrakları (hedefsiz, düşme hattı, şampiyonluk yarışı): etkisiz (+0,00004). Avrupa kupası katılımı verisi yok |
| Sezon başı / sonu davranışı | 🟡 | football-data | Sezon evresi etkisiz; koşul kırılımları `dynamics_study.json` |
| İlk yarı / ikinci yarı farkı | 🟡 | football-data devre skorları, StatsBomb | İkinci yarı eğilimi tahmine katkısız (+0,00003) |
| 15 dakikalık gol zamanlaması | ⬜ | StatsBomb 2015/16 | Sırada |
| Öne geçme / geriye düşme reaksiyonları | ⬜ | StatsBomb 2015/16 | Sırada |
| Kırmızı kart, oyuncu değişikliği, skor durumu | ⬜ | StatsBomb 2015/16 | Sırada |
| Canlı model yeniden oynatma testi | ⬜ | StatsBomb 2015/16 | Sırada |
| Historical Similarity Engine | ⬜ | football-data | Sırada |
| Ligler arası farklar, genellenebilirlik | 🟡 | football-data | Lig bazında kırılım `dynamics_study.json`; çapraz lig eğitim testi sırada |
| Avrupa kupaları, ligler arası güç | ⏳ | Erişilebilir kaynakta kupa maçı sonuçları yok (football-data yalnız lig; StatsBomb kupa verisi çoğunlukla finaller) | |
| Belirsizlik, görüş ayrılığı, kalibrasyon | ⬜ | football-data | Sırada |
| Otomatik hata sınıflandırma, hipotez üretimi | ⬜ | | Sırada |

## 3. İleriye dönük tahmin günlüğü

| Gereksinim | Durum |
|---|---|
| Gerçek zaman damgası (`predicted_at`), veri özeti (`data_sha256`), kod sürümü (`code_commit`), model | ✅ |
| Sonuçlananların otomatik değerlendirilmesi | 🟡 RPS ve piyasa karşılaştırması var; Brier, log-loss, kalibrasyon sırada |
| Lig / takım / model / maç karakteristiği kırılımı | ⬜ |
| Fikstür eksikliği nedeniyle kaçırılan maçlar | ⬜ |
| Doğrulanmamış lig ve modellerin işaretlenmesi | ✅ (`sürüm_durumu`) — satır bazında işaret sırada |

## 4. Arayüz

| Ekran | Durum |
|---|---|
| Veri yükleme, doğrulama, tahmin, deney | ✅ |
| Veri kapsamı, maç analizi, model karşılaştırma, kör test geçmişi, veri kalitesi, hipotezler, gelişim durumu (ayrı ekranlar) | ⬜ |

## 5. Kilitli setler

| Set | Kapsam | Durum |
|---|---|---|
| A | Süper Lig 2023/24–2024/25 | Açıldı (v3 reddedildi) |
| B | Süper Lig 2025/26 | Açıldı (v4 belirsiz) |
| C | Süper Lig 2026/27 (126 maç) | Mühürlü |
| D | 5 lig 2023/24–2024/25 | Açıldı (v6 kabul) |
| E | 5 lig 2025/26 | Mühürlü |
| F | 5 lig 2026/27 (657 maç) | Mühürlü |

## 6. Sıradaki adımlar (sırayla)

1. StatsBomb: gol zamanlaması, skor durumu reaksiyonları, kırmızı kart, rotasyon, xG–skor farkı, oyun stili.
2. Canlı model ve yeniden oynatma testi.
3. Kalibrasyon, görüş ayrılığı, otomatik hata sınıflandırma.
4. Benzer maç motoru.
5. Günlük değerlendirmesinin genişletilmesi.
6. Arayüz ekranları.
7. İsabetli şut payı adayı için ön kayıt (kilitli set E) değerlendirmesi.
