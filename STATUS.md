# Proje durumu

Son güncelleme: 2026-12-14 (haftalık hata araştırması: H20–H22) · Dal: `claude/zealous-cori-5okand` → testler + tarayıcı testi geçince `main` → GitHub Pages.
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

## 2. Araştırma alanları (hepsi sınanan hipotezdir, kabul edilmiş kural değil)

| Alan | Durum | Veri | Sonuç / not |
|---|---|---|---|
| Rakip gücüne göre düzeltilmiş performans | ✅ | football-data | Sınandı: v1'e katkısı yok, 20 maçta kötüleştiriyor (Elo zaten rakibe göre düzeltiyor) |
| Son 3/5/10/20 maç ve koşullar | ✅ | football-data | Hiçbir pencere anlamlı katkı vermiyor; koşul kırılımları (sezon başı/sonu, dengeli/favorili, lig) `dynamics_study.json` |
| İç saha / deplasman performansı | ✅ | football-data | Mekâna özel form küçük katkı (−0,00024); modele alınmadı |
| Gerçek xG, xGA ve skor farkı | ✅ / 🟡 | StatsBomb 2015/16 (gerçek xG); güncel ligler için isabetli şut vekili | xG farkı geleceği averajdan iyi öngörüyor, bitiricilik kalıcı değil. Vekil (isabetli şut payı + bitiricilik şansı) **v8 ile yürürlükte**. Güncel gerçek xG verisi yok |
| Hücum ve savunmanın ayrı modellenmesi | ✅ | football-data | v5 Poisson (ayrı hücum/savunma), v8'in bileşeni |
| Oyuncu, kadro, sakatlık, ceza, rotasyon | 🟡 / ⏳ | StatsBomb ilk 11'leri | Rotasyon: zayıf olumsuz etki (−0,02 xG/değişiklik, karıştırıcılı). Sakatlık/ceza: erişilebilir kaynakta yok |
| Dinlenme, fikstür yoğunluğu, yorgunluk | 🟡 / ⏳ | football-data (yalnız lig) | Dinlenme farkı kötüleştiriyor, yoğunluk etkisiz. Kupa/Avrupa maçları olmadan yorgunluk eksik ölçülüyor |
| Oyun karakteristikleri, taktik eşleşme | ✅ | StatsBomb 2015/16 | Stil artık xG'nin %3,7'sini açıklıyor; ileri pres payı tek anlamlı terim; taktik etkileşim desteklenmedi |
| Puan durumu, şampiyonluk, Avrupa, küme düşme | ✅ / ⏳ | football-data | Motivasyon bayrakları ve sıra farkı katkısız/kötüleştirici. Avrupa kupası katılımı verisi yok |
| Sezon başı / sonu davranışı | ✅ | football-data | Sezon evresi tek başına etkisiz |
| İlk yarı / ikinci yarı farkı | ✅ | football-data, StatsBomb | İkinci yarı eğilimi kalıcı değil; gollerin %56'sı ikinci yarıda |
| 15 dakikalık gol zamanlaması | ✅ | StatsBomb 2015/16 | Yoğunluk maç ilerledikçe artıyor; canlı modelde kullanılıyor |
| Öne geçme / geriye düşme reaksiyonları | ✅ | StatsBomb 2015/16 | Geride kalan hafif artış (×1,03); "öne geçen geri çekilir" net desteklenmedi |
| Kırmızı kart, oyuncu değişikliği, skor durumu | ✅ | StatsBomb 2015/16 | Eksik ×0,59, rakip ×1,64; değişiklik zamanlaması skora bağlı |
| Canlı model yeniden oynatma testi | ✅ | StatsBomb 2015/16 | Tam model 45–75. dk'da sade modelden anlamlı iyi; arayüzde hesaplayıcı |
| Historical Similarity Engine | ✅ | football-data | `similarity.py`; tahmin olarak v6'dan kötü → açıklama aracı (maç analizi ekranı) |
| Ligler arası farklar, genellenebilirlik | ✅ | football-data | Çapraz lig eğitimi farkı çoğunlukla < 0,001 RPS |
| Avrupa kupaları, ligler arası güç | ⏳ | Erişilebilir kaynakta kupa maçı sonuçları yok | |
| Belirsizlik, görüş ayrılığı, kalibrasyon | ✅ | football-data | ECE ≈ 0,015; yüksek ayrılıkta v5 kötü, ortalama koruyor; maç analizinde gösteriliyor |
| Otomatik hata sınıflandırma, hipotez üretimi | ✅ | football-data | `model_diagnostics.py` (geliştirme) ve `forward_eval.py` (kör test); z ≥ 3 yoğunlaşmalar aday hipotez olarak listeleniyor |

## 3. İleriye dönük tahmin günlüğü

| Gereksinim | Durum |
|---|---|
| Gerçek zaman damgası, veri özeti, kod sürümü, model, sürüm durumu (satır bazında) | ✅ |
| Sonuçlananların otomatik değerlendirilmesi (RPS, Brier, log-loss, 1X2, kalibrasyon) | ✅ (`forward_eval.py`, `evaluation_all.json`) |
| Lig / takım / model / sürüm durumu / favori gücü kırılımı, başarısızlık türleri | ✅ |
| Fikstür eksikliği nedeniyle kaçırılan maçlar | ✅ (`kaçırılan_maçlar`) |
| Doğrulanmamış lig ve modellerin işaretlenmesi | ✅ |
| Gölge aday tahminleri (Süper Lig ve ikinci liglerde v8, yürürlükteki sürümle aynı anda) | ✅ `shadow_<lig>.csv` |
| Biçimsel ara değerlendirme (ön kayıt: `research/preregistration_forward.md`; G1 Süper Lig 300 maç, G2 ikinci ligler 1000 maç) | ⏳ yeterli maç birikmesi bekleniyor |

## 4. Arayüz (aşama 4: kullanıcı veri girmez; her şey hazır gelir)

| Bölüm | Durum | Not |
|---|---|---|
| Ana Sayfa (bülten, tekli analizler, kuponlar, skor, canlı ve performans özetleri; hızlı erişim düğmeleri) | ✅ | Bülten GitHub Actions'ta her 3 saatte üretilir (`research/bulletin_run.py`) |
| Günün Bülteni: oranlı tercih listesi | ✅ | Yalnızca gerçek piyasa oranı ≥ 1,30 olan seçenekler (şu an kaynakta yalnızca MS 1/X/2 ve 2,5 Alt/Üst oranı var). Piyasa oranı, model olasılığı ve model güvenilirliği ayrı alanlar. Oran zamanı ve yaşı gösterilir; 24 saatten eski oran "güncel değil" uyarısı alır. Başlamış maçlar istemcide dakikada bir listeden düşer. Filtreler: olasılık, oran, lig, gün, başlama saati, sonuç türü, güvenilirlik; sıralama olasılık/oran/saat |
| Günün Bülteni: maç analizleri | ✅ | Oranı olmayan istatistiksel tahminler (çifte şans, 0,5/1,5 üst, takım golleri, İY…) yalnızca burada |
| Simülasyon Kuponları (3 civarı 2,6–3,8 · 5 civarı 4,2–6,5 · 15+ 12,5–30) | ✅ | En az 2 ayak; bir maç bütün kuponlarda en fazla bir kez; ayak oranı ≥ 1,30; güvenilirliği düşük ayak yok; günün ilk kuponu sabitlenir ve aynen gösterilir; maçlar arası bağımlılık ölçüldü (`coupon_dependence.json`, |ρ|<0,01) ve olasılık aralığına yansıtılır; uygun seçenek yoksa üretilmez |
| Canlı Analiz | ⏸️ | **Duraklatıldı (13.12.2026):** API-Football hesabı askıya alındı; işçi `LIVE_SOURCE="paused"` ile hiçbir dış sorgu yapmıyor. Altyapı korunuyor: modüler sağlayıcılar (`worker/src/providers/`), 401/403/429'da otomatik kilit, sonraki gol ve skor dağılımı, maç öncesi–canlı karşılaştırma, veri yaşı uyarısı. Canlı tamamlanmış SAYILMAZ |
| Geçmiş Performans | 🟡 | Tekli, oranlı liste, skor, 3 kupon kategorisi, canlı, lig, tür, oran aralığı, olasılık aralığı; gün/hafta/ay/tüm; kural tabanlı hata sınıfları. Sonuçlar maçlar oynandıkça birikir |
| Ayarlar → Araştırma Merkezi (eski 9 ekran) | ✅ | Pyodide yalnızca burada yüklenir |
| Mobil uyum | ✅ | Telefon görünümünde denetlendi |

### 4.1 Sonuç türü doğrulaması (`research/results/selection_validation.json`, 21 lig, 2022/23–2024/25 ileriye doğru)
Kural: log-loss lig sıklığından anlamlı iyi **ve** ECE ≤ 0.03; ligde ECE > 0.05 ise o ligde gizlenir.

| Tür | Durum |
|---|---|
| Maç sonucu, çifte şans | ✅ doğrulandı |
| İlk yarı sonucu | ✅ doğrulandı |
| Takım golleri (ev/dep 0,5 ve 1,5 üst) | ✅ doğrulandı |
| Toplam gol 0,5 / 1,5 / 2,5 / 3,5 alt-üst, İY 1,5 üst, 2Y 1,5 üst | ✅ v5g (λ toplamı lig ortalamasına w=0.5 büzülür; w 2022/23'te seçildi, ön kayıtlı onay testi 15 lig 2025/26'da doğrulandı — `goal_calibration_confirm.json`) |
| 4,5 alt-üst, karşılıklı gol, İY 0,5, 2Y 0,5 | ⬜ onay testinde doğrulanmadı; olasılık gösterilmiyor |
| Korner, kart | ⬜ doğrulanmadı (ECE 0.02–0.05, tabandan iyi değil) |
| Skor dağılımı | ✅ Poisson seçildi (Dixon–Coles log-loss'ta +0.0012 kötü); geliştirmede birinci skor %12.5, ilk üç %33 |

### 4.2 Veri kaynakları
| İhtiyaç | Kaynak | Durum |
|---|---|---|
| Fikstür + 1X2 ve 2,5 oranları (piyasa ortalaması) | football-data.co.uk `fixtures.csv` | ✅ ücretsiz, kimlik gerekmez; haftada ~2 kez güncellenir (oranlar canlı değil) |
| Sonuçlar, devre skoru, şut, korner, kart | football-data.co.uk sezon dosyaları | ✅ |
| Ek ligler (Avusturya, Japonya, Norveç, Polonya, ...) | `new_league_fixtures.csv` | ⬜ değerlendirilmiyor: geçmişte devre/şut/korner verisi yok, modeller doğrulanmadı |
| Canlı dakika/skor/şut/xG/kart | API-Football v3 (ücretsiz) | 🟡 erişim doğrulandı (12.12.2026): `fixtures?live` (skor, dakika, olaylar), `fixtures/statistics` (gerçek xG dahil), `fixtures/lineups`, `injuries`. Sınır: günde 100 sorgu → gerçek zamanlı değil (15–60 dk). İşçi anahtar bekliyor. |
| Çifte şans, KG, korner, kart oranları | — | Kaynakta yok; uydurulmuyor |

**Altyapı değerlendirmesi:** Bülten için GitHub Actions (her 3 saatte) + GitHub Pages yeterli ve ücretsiz. Canlı analiz için yetersiz:
Actions zamanlayıcısı en sık 5 dakikadır ve gecikmelidir. Canlı veri bağlanırsa ücretsiz bir uç işlev (ör. Cloudflare Workers ücretsiz katman)
anahtarı gizli tutarak dakikalık güncelleme yapabilir; bu da yeni hesap/yetkilendirme gerektirir.

## 5. Kilitli setler

| Set | Kapsam | Durum |
|---|---|---|
| A | Süper Lig 2023/24–2024/25 | Açıldı (v3 reddedildi) |
| B | Süper Lig 2025/26 | Açıldı (v4 belirsiz) |
| C | Süper Lig 2026/27 (126 maç) | Mühürlü |
| D | 5 lig 2023/24–2024/25 | Açıldı (v6 kabul) |
| E | 5 lig 2025/26 | Açıldı (v8 DAHA İYİ → yürürlükte) |
| F | 5 lig 2026/27 (657 maç) | Mühürlü |

## 6. Yürürlükteki sürümler

| Lig | Sürüm | Dayanak |
|---|---|---|
| Süper Lig | v1 | Kilitli set A, B |
| Premier League, La Liga, Serie A, Bundesliga, Ligue 1 | v8 | Kilitli set E |
| İkinci ligler (E1, SP2, I2, D2, F2) | v1 (sınanmadı) | Varsayılan |

## 7. Sıradaki adımlar (sırayla)

1. Süper Lig ve ikinci ligler için v8: gölge tahminler kaydediliyor; ön kayıtlı ara noktada (G1/G2) karar.
2. ~~Bundesliga beraberlik yoğunlaşması~~ → geliştirmede sınandı, desteklenmedi (FINDINGS §11).
3. Canlı modelin güncel liglere taşınması: güncel olay verisi gerektirir (⏳).
4. Kilitli set F (5 lig 2026/27): yalnızca geliştirmede tutarlı kazanç gösteren bir sonraki aday için.

## 8. Aşama 3 iş kuyruğu (2026-12-12'de başladı; oturum kesilirse buradan sürdürülür)

| No | Modül | Durum | Çıktı |
|---|---|---|---|
| Q1 | Güncel açık olay verisi (StatsBomb ≥2018 sezon/turnuvaları) + dönemler arası geçerlilik | ✅ (630 güncel maç; 2015 canlı modeli güncelde sade modelden iyi 30/75/85. dk) | `research/statsbomb.py --set güncel`, `results/era_study.json` |
| Q2 | Oyuncu zekâsı (oyuncu xG/xA katkısı, ilk 11 kalitesi, yokluk, süreklilik, rotasyon, değişiklikler) | 🟡 (ilk 11 kalitesi 2015'te RPS −0.0008 DAHA İYİ; güncelde belirsiz. Yaklaşan maçlar için kadro verisi yok → üretimde ⏳) | `results/player_study.json` |
| Q3 | Takım karakteri (skor durumu, ilk/son dakikalar, eksik oyuncu, güçlü/zayıf rakip) ve tahmine bağımsız katkısı | ✅ sınandı: takıma özgü biçim yarım sezonluk veriyle tahmini KÖTÜLEŞTİRDİ (BH q<0.05) | `results/team_character.json` |
| Q4 | Canlı motor: son 5/10/15 dk xG, şut kalitesi, baskı, kart, değişiklik, kalan süre, takım karakteri; dakika dakika yeniden oynatma | 🟡 yeniden oynatma ✅ (ivme/pres/şut kalitesi ayırt edilemedi); canlı akış işçisi kuruldu, anahtar bekleniyor; canlı tahminler 15/30/45/60/75/85. dk'da kaydedilip Geçmiş Performans'ta RPS/Brier/log-loss ile değerlendirilir | `futbol_lab/inplay.py`, `results/live_replay.json` |
| Q5 | Motivasyon/senaryo motoru (sezon simülasyonu ile şampiyonluk/Avrupa/düşme olasılığına maç etkisi) | ✅ sınandı: desteklenmedi (+0.00036) | `futbol_lab/scenario.py`, `results/scenario_study.json` |
| Q6 | Benzer maç motoru: maç içi durumlar, örneklem büyüklüğü ve belirsizlik | ✅ (tahminde canlı modelden zayıf; açıklama amaçlı) | `futbol_lab/similarity.py` |
| Q7 | Tutarlı sonuç olasılıkları: ilk/ikinci yarı, toplam gol, KG, skor, sonraki gol, gol zamanı, kart | ✅ (tutarlılık testli; yayın kararı §4.1) | `futbol_lab/markets.py`, `results/markets_study.json` |
| Q8 | Otomatik hata araştırması (veri eksikliği / model yanlılığı / takım karakteri / olağan dışı olay / doğal belirsizlik) + çoklu test denetimi (BH) | ✅ (başarısızlıkların %44'ü doğal belirsizlik; BH sonrası yeni sistematik hipotez yok) | `results/error_research.json` |
| Q9 | Gölge modellerin genişletilmesi ve aynı maçlarda karşılaştırma | 🟡 (Süper Lig ve ikinci liglerde v8 gölge) | |
| Q10 | Arayüz: araştırma ekranları (canlı test, oyuncu, karakter, senaryo, sonuç olasılıkları, hata analizi) | ✅ (Araştırma Merkezi → Araştırma çalışmaları) | |

Kural: canlı sistem gerçek zamanlı veri akışı olmadan "tamamlandı" sayılmaz; yalnızca yeniden oynatma testleri yapılabilir.

## 9. Aşama 4 iş kuyruğu (hazır bülten deneyimi)

| # | İş | Durum |
|---|---|---|
| B1 | Seçenek türü doğrulaması (21 lig) | ✅ |
| B2 | Otomatik bülten + kayıt + değerlendirme (`research/bulletin_run.py`, her 3 saatte) | ✅ |
| B3 | Yeni menü ve ekranlar | ✅ |
| B4 | Toplam gol/KG için λ toplam düzeyi kalibrasyonu | ✅ v5g: 6 tür onaylandı, KG/4,5/İY 0,5/2Y 0,5 onaylanmadı |
| B5 | Korner/kart modelleri (hakem etkisi, dağılım) | ⬜ |
| B6 | Canlı veri kaynağı | ⏸️ API-Football askıda → işçi duraklatıldı. Yeniden açmak: destek hesabı açınca `worker/wrangler.toml` içinde `LIVE_SOURCE = "api-football"` + yeniden yayın (kilit KV `block:api-football` varsa silinmeli). Cloudflare API belirteci 19.12.2026'da sona erer |
| B8 | Alternatif ücretsiz canlı kaynak araştırması | 🟡 bkz. §10 |
| B9 | Dinlenme süresi / fikstür yoğunluğu | ✅ çalışıldı, modele eklenmedi (bkz. §10) |
| B7 | Ek ligler (new_league) için yalnızca 1X2 doğrulaması | ⬜ |


## 10. Aşama 6 (13.12.2026): canlı kaynak askıda, bülten/kupon kuralları

**Canlı veri alternatifleri** (bu ortamdan resmi sayfalar açılamadı; bilgiler üçüncü taraf kaynaklardan, etkinleştirmeden önce doğrulanmalı):

| Kaynak | Ücret / yetki | Kapsam | Canlılık | Karar |
|---|---|---|---|---|
| API-Football (mevcut) | Ücretsiz, anahtar | Geniş; olay + istatistik + xG | 15–60 dk (günde 100 sorgu) | Askıda; destek yanıtı bekleniyor |
| football-data.org | Ücretsiz, **kayıt + anahtar (yeni yetkilendirme)** | 12 lig/turnuva | Ücretsiz pakette skorlar gecikmeli veya yok (kaynaklar çelişkili); 10 sorgu/dk | Kullanıcı kararı gerektirir |
| OpenLigaDB | Ücretsiz, anahtarsız; lisans ODbL olduğu bildiriliyor | Bundesliga, 2. Bundesliga | Topluluk girişli; gecikebilir; dakika/kart/şut yok, yalnızca goller | Aday sağlayıcı yazıldı (`providers/openligadb.js`, birim testli) ama **etkin değil**: koşullar doğrulanmadı |
| TheSportsDB | Canlı skor yalnızca ücretli (Patreon) anahtarla | — | 2 dk | Ücretli → kullanılmaz |

**Yeni çalışmalar (yalnızca geliştirme verisi, ≤ 2024/25):**
- `research/coupon_dependence.py`: aynı gün aynı lig maçlarının sonuç artıkları arası korelasyon ≈ 0 (favori kazanır ρ=0,0007 [−0,0045; 0,0061]; 2,5 üst ρ=−0,0046 [−0,0092; 0,0009]; 96.282 çift). Kupon olasılığına bu aralık yansıtılıyor.
- `research/rest_days_study.py`: dinlenme farkı (yalnızca lig maçlarından, vekil ölçüt) 8 testten 1'inde BH-anlamlı (ev 1–2 gün daha az dinlenmişken 2,5 üst +1,8 puan) ama monoton değil (≥3 gün farkta −0,7); büyük olasılıkla takvim (hafta içi turu) etkisi. **Modele eklenmedi**; aday hipotez H16 olarak kaydedildi, bağımsız teste kadar beklemede.

**Devam eden eksikler:** canlı veri (kaynak yok), oranı olan tür sayısı az (kaynakta yalnızca 1X2 ve 2,5), oranlar ~1–3 gün eski olabiliyor (fixtures.csv haftada birkaç kez güncelleniyor), korner/kart (B5), ek ligler (B7), kadro/oyuncu verisi (yaklaşan maçlar için kaynak yok), teknik direktör değişikliği (veri yok).

## 11. Veri kaynakları ve günlük kör test (12 Aralık 2026)

### Günlük kör test
| Bileşen | Durum | Not |
|---|---|---|
| 12 Aralık kesiti (22.54 TR = 19:54 UTC) | **tamamlandı** | `research/daily_tests/2026-12-12/snapshot.json`, SHA-256 `cf6ce126…`, commit 7cab3e6 (20:00 UTC). 103 maç: 4 maç önü kayıt, 99 sonradan üretilmiş kör tahmin (girdi: 12 Aralık öncesi sonuçlar + 11 Aralık 13:07 oranları). 14 maçta gerçek maç önü bülten kaydı, 6 maç önü kupon ayrıca saklandı. Geriye dönük kupon üretilmedi. |
| Değerlendirme | **kısmen** | 61/103 maç sonuçlandı (Wikipedia + OpenLigaDB; Almanya'da iki kaynak tutarlı). Bekleyen 42: 17 İskoçya (Wikipedia'da kullanılamaz), Wikipedia tablosu henüz güncellenmemiş ligler (Serie B, Belçika, Ligue 2) ve geç başlayan maçlar; otomatik dolacak. |
| Otomasyon | **tamamlandı** | `forward.yml` her 3 saatte `day_test.py auto`: günün ilk çalıştırmasında o günün tahminleri sabitlenir (`prospective-log/daily_tests/`), bütün günler yeniden değerlendirilir → `bulletin/daily_tests.json` → Geçmiş Performans "Günlük kör testler". |
| Bütünlük | **tamamlandı** | Her değerlendirmede SHA-256 denetlenir; tahmin ve sonuç verisi ayrı dosyalarda. |

### Sonuç kaynakları (işçi `/results`, `worker/src/results.js`)
| Kaynak | Durum | Kapsam / sınır |
|---|---|---|
| Wikipedia (MediaWiki API, CC BY-SA) | **etkin** | 17 lig, maç sonu skoru. Doğrulama: 2.284/2.284 skor football-data.co.uk ile aynı. Tarih yok → yalnızca test günü maçı, başlamadan ≥2,5 saat sonra, daha önce oynanmamış eşleşme; İskoçya hariç. GitHub Actions'ta çalışır. Ayrıntı: `research/DATA_SOURCES.md`. |
| OpenLigaDB | **etkin** | Açık, anahtarsız API; Bundesliga + 2. Bundesliga; dakikalar içinde. Lisans metni (openligadb.de/lizenz) bu ortamdan okunamadı. |
| TheSportsDB (ücretsiz anahtar "123") | **etkin, kısıtlı** | Resmî API; geniş kapsam (Türkiye dahil, topluluk verisi). İlk denemede 429 (paylaşılan IP sınırı); saatlik yeniden denenir, kilitlenmez. |
| football-data.org | **hazır, anahtar bekliyor** | Ücretsiz kayıt gerekir; 12 turnuva (TR/BE/SCO/GR yok), dakikada 10 istek. Anahtar Cloudflare gizli değişkeni `FOOTBALL_DATA_ORG_KEY` olarak eklenmeli. |
| football-data.co.uk | **etkin (temel)** | Sezon dosyaları; 2–5 gün gecikme. |
| Sportmonks ücretsiz | değerlendirildi | Yalnızca Danimarka + İskoçya Premiership; kayıt gerekir. |
| Mackolik, Sahadan, SofaScore, Flashscore, FotMob, LiveScore, ESPN, lig siteleri (ve bunlar için yazılmış açık kaynak kazıyıcılar) | **kullanılmıyor** | Otomatik erişim yasak (FotMob, Flashscore, Bundesliga açıkça) ya da izin doğrulanamadı / resmî API yok. |
| The Odds API (oran) | değerlendirildi | Ücretsiz 500 kredi/ay (kayıt); güncel oran için aday, henüz bağlı değil. |
| Wikipedia/Wikidata | değerlendirildi | CC BY-SA; teknik direktör/kadro için aday, henüz bağlı değil. |

Eşleştirme: aynı gün + lig içinde iki takımın birlikte ad benzerliği; belirsizse eşleşme yapılmaz (eksik kalır). Kaynaklar arası farklı skor → "çelişkili", değerlendirmeye girmez. Her sonuç kaynağı ve alınma zamanıyla saklanır.

### Bekleyenler
- Canlı veri: izinli ücretsiz kaynak yok (API-Football askıda). Sportmonks ücretsiz paketi yalnızca İskoçya için canlı olabilir.
- Maç önü kadro, sakatlık ve teknik direktör: izinli ücretsiz geniş kapsamlı kaynak bulunamadı.
- Güncel oranlar: The Odds API kaydı gerekiyor.

## 12. Hatalardan öğrenme döngüsü (13 Aralık 2026)
| Bileşen | Durum | Not |
|---|---|---|
| Maç sonrası hata incelemesi (`futbol_lab/postmortem.py`) | **tamamlandı** | Her başarısız tahmin için: kırmızı kart, isabetli şut farkı (oyun da tersine mi / oyun üstündü ama gol yok mu), tahmin anı → kapanış oranı hareketi (geç bilgi), son 5 maç formu, model–piyasa ayrışması, veri yeterliliği. İstatistik yoksa "açıklanamadı (istatistik bekleniyor)"; neden uydurulmaz. |
| Sistematik hata taraması (`bulletin/error_scan.json`) | **tamamlandı** | Lig, sonuç türü, taraf, model–piyasa farkı ve olasılık dilimine göre ortalama (olasılık − gerçekleşme); BH q<0,10, n≥30. İlk gün: anlamlı sapma yok (669 tahmin, tek gün). |
| Haftalık araştırma görevi | **kuruldu** | Her pazartesi 10.37 (TR), yeni bulut oturumu: hatalardan hipotez → geliştirme verisinde sınama → yalnızca bağımsız testte doğrulananı sürüme alma. |
| Makul oran | **tamamlandı** | Ana liste ve kuponlarda en düşük oran 1,50 (önce 1,30). Çifte şans ve 0,5/1,5 üst gibi oranı olmayan/düşük oranlı sonuçlar yalnızca maç analizinde. |
| Canlı (anlık) tahmin | **veri nedeniyle beklemede** | İzinli canlı kaynak yok; maç önü tahminler her 3 saatte yenilenip kaydediliyor. |

## 14. Sanal kasalar (parasız simülasyon) — 14 Aralık 2026
| Bileşen | Durum | Not |
|---|---|---|
| Üç sanal kasa (Model tekli · 2,5 Üst tekli · Sistem kuponları) | **çalışıyor** | 1000 sanal birimle başladı, sabit 20 birim/bahis; günden güne bakiyesiyle devam eder (`research/virtual_bankroll.py`, `bulletin/kasalar.json`) |
| Günlük sabitleme | **otomatik** | Günün ilk çalıştırmasında yalnızca başlamamış maçlar için; SHA-256 ile mühürlü; sonradan değiştirilmez |
| 15 ve üzeri kupon | **güncellendi** | Kupon kurucu en fazla 8 ayak kullanabilir (önce 6); bir maç yine yalnızca bir kuponda |
| Arayüz | **yayında** | Simülasyon Kuponları ekranında kasa bakiyeleri ve gün gün seçimler |
| Bilinen sınır | — | Oranlar fikstür dosyasındaki piyasa ortalaması (güncel olmayabilir); GitHub zamanlayıcısı bazı çalıştırmaları atlıyor |

## 15. football-data.org entegrasyonu — 15 Aralık 2026
| Bileşen | Durum | Not |
|---|---|---|
| Anahtar ve işçi | **çalışıyor** | `worker/src/fdorg.js`; tick başına ≤ 6 istek, 401 kilidi, 429 beklemesi; anahtar dışarı çıkmaz |
| Fikstür | **çalışıyor** | fixtures.csv + football-data.org birleşik (bülten ve günlük kör test); fixtures.csv yoksa da çalışır |
| Sonuçlar | **kısmen** | Kaynak sonuçları ~1 gün gecikmeli veriyor; kör testte ek kaynak |
| Puan durumu | **çalışıyor** | 9 yarışma; co.uk ile tutarlılık denetimi (çelişki raporlanır) |
| Son sonuçlar (geçmiş performans) | **çalışıyor** | Sezon dosyasında olmayan bitmiş maçlar (yalnızca skor/ilk yarı) model geçmişine eklenir |
| Şampiyonlar Ligi | **yalnızca veri** | Fikstür ve sonuçlar gösterilir. Ligler arası model tarihsel bağımsız testte doğrulandı (§16) ama gölge kayıt henüz kurulmadı → olasılık üretilmez |
| Oranlar | **eksik** | football-data.org ücretsiz pakette oran yok. Oranlı tercih, kupon ve sanal kasa seçimleri hâlâ fixtures.csv'ye bağlı; o dosya eskiyse yalnızca oransız (detay) tahmin üretilir |

## 16. Denetim ve araştırma turu — 15 Aralık 2026

| İş | Durum | Not |
|---|---|---|
| 12–14 Aralık kapsamlı kör test raporu | **tamamlandı** | `research/daily_tests/SUMMARY_2026-12-12_2026-12-14.md`; maç önü / sonradan ayrı; `research/blind_test_summary.py` ile tekrar üretilebilir. Model değiştirilmedi |
| football-data.org sonuç toplayıcısı anahtarı kullanıyor mu | **doğrulandı** | 15 Ara 07:45 UTC: "football-data.org: tamam"; sonuçlar kaynakta ~1 gün gecikmeli |
| Cloudflare KV günlük yazma sınırı (1000) | **düzeltildi** | Önceki düzen günde ~1150 yazmaya gidiyordu; artık iş yokken yazılmıyor (~400/gün). İşçi sürümü e2d47d2c |
| Southampton puan çelişkisi | **çözüldü (kaynaklı)** | G-B-M ve goller iki kaynakta aynı; −4 puan silme Wikipedia (BBC kaynaklı) ve football-data.org ile teyitli. `PUAN_DÜZELTMELERİ` kaydı; kayıtsız farklar çelişki olarak kalır |
| Cloudflare izni 19 Aralık'ta bitince | **doğrulandı** | İşçinin zamanlanmış işleri ve GitHub Actions bu izne bağlı değil. Yalnızca işçi kodunu yeniden yayınlamak için gerekir (`worker-deploy.yml` gizli değişken yoksa adımı atlar) |
| football-data.co.uk kullanım koşulu | **kullanıcı kararı gerekiyor** | Sayfa: kullanım "bireyler için; ticari ya da otomatik bot/kazıyıcı/yapay zekâ kullanan veri eğitim ürünleri için değil". İndirmeler azaltıldı (geçmiş sezonlar önbellekte, güncel sezon en fazla 6 saatte bir) |
| The Odds API araştırması | **tamamlandı, kayıt kullanıcıda** | Ücretsiz 500 kredi/ay; tüm hedef ligler (Ligue 2 doğrulanmadı); h2h+totals lig başına 2 kredi. Ayrıntı `research/DATA_SOURCES.md` |
| Canlı veri alternatifleri | **izinli ücretsiz kaynak yok** | ESPN, LiveScore, OddsPortal koşulları otomatik erişimi yasaklıyor; Sportmonks ücretsiz paket yalnızca Danimarka + İskoçya |
| Avrupa kupaları ligler arası model | **tarihsel testte doğrulandı, aktif değil** | H23 doğrulandı, H24 belirsiz; ev sahibi kalibrasyonu zayıf (FINDINGS §15). Sonraki adım: ŞL 19 Ocak maçları için gölge kayıt |
| Canlı model yeniden oynatma | **önceden tamamlandı** | `results/live_replay.json`: son 5/10/15 dk xG, baskı, şut kalitesi ve değişiklikler temel modele ölçülebilir katkı yapmadı; yeni canlı kaynak olmadan ek test yapılmadı |

## 17. Haftalık hata araştırması (14 Aralık 2026; 15 Aralık'ta oturum kayıtlarından yeniden kuruldu)
| Bileşen | Durum | Not |
|---|---|---|
| Kör test özeti (12–13 Ara, 120 maç) | **tamamlandı** | Öne çıkan tahminler %70,7 isabet (ort. olasılık ≈ %70), Brier 0,183; oranlı liste %39,7 (beklenen %39,4, n=579); 1X2 RPS model 0,2139 / piyasa 0,2037; sonuçlanan 4 kuponun 4'ü tutmadı. FINDINGS §14 |
| Hata incelemesi | **kısmen** | Şut/kart/kapanış oranı yayımlanmadı (football-data dosyaları 7–9 Ara) → çoğu hata "açıklanamadı"; uydurulmadı. Örüntü: piyasadan iyimser tercihler ve piyasadan "alt" görülen gollü maçlar |
| H20 (piyasadan iyimser) | **geliştirmede destekleniyor** | Model ağırlığı 0 seçiliyor: model piyasaya bilgi eklemiyor. Z5 → ileriye dönük denetim (300 seçenek / 28.02.2027) |
| H21 (sezon içi gol hedefi) | **gölge model** | −0,00113 log-loss, tutarlı; mühürlü set açılmadı; `gölge.H21` bülten + kesitte kaydediliyor; ön kayıt `research/preregistration_H21_shadow.md` (1.500 maç / 31.05.2027) |
| H22 (mekân, son 5 gol) | **aktif değil** | Anlamlı ama pratik eşik altında |
| Site: Geçmiş Performans (14.12 kontrol) | **eksik** | "Günlük kör testler" ve sistematik tarama doğru görünüyor (12 Ara 472/677, 13 Ara 255/351). Ancak oranlı liste, tekli tahminler, kupon ve skor bölümleri 0 sonuç gösteriyor ("bekleyen 949"): `performance.json` sonuçları yalnızca football-data.co.uk sezon dosyalarından alıyor (son güncelleme 7–9 Ara), kör testin kullandığı Wikipedia/OpenLigaDB sonuçlarını kullanmıyor |
| Mühürlü setler | **değişmedi** | C ve F mühürlü; aktif model değişmedi |

**Sonraki hafta için:** (1) football-data dosyaları güncellenince 12–14 Ara hatalarını şut/kart/kapanış oranıyla yeniden incele; (2) H20 denetimi için
ana listedeki piyasadan >5 puan iyimser seçeneklerin sayısını izle (fark bakılmadan); (3) Yunanistan "fazla temkinli" işaretinin sürüp sürmediğine bak
(henüz hipotez değil); (4) kupon ayaklarında piyasadan iyimser seçenekleri dışlama önerisini kullanıcıya sun (ürün kararı).
(5) `performance.json` değerlendirmesini kör testin sonuç kaynaklarıyla (Wikipedia/OpenLigaDB, çapraz denetimli) besle; böylece Geçmiş Performans bölümleri football-data gecikmesini beklemez.

## 18. Araştırma turu — 15 Aralık 2026 (kullanıcı maddeleri 1–7)
| İş | Durum | Not |
|---|---|---|
| 14 Ara haftalık araştırmanın kaydı | **tamamlandı** | Oturum kendi içinde onay beklediği için commit etmemişti; değişiklikler oturum kayıtlarından aynı sırayla yeniden uygulandı, sonuç dosyası aynı betiklerle yeniden üretildi (`cdc4596`). Mühürlü setler değişmedi |
| football-data.co.uk otomatik indirme | **durduruldu** | `FDCO_DOWNLOAD` ≠ `izinli` olduğu sürece hiçbir indirme yok; önbellekteki dosyalar ve doğrulanmış sonuçlar korunuyor. İzin e-postası taslağı ve saklama değerlendirmesi `research/FOOTBALL_DATA_CO_UK.md` |
| Oranlı tercih, kupon, sanal kasa | **veri nedeniyle beklemede** | Yeni oran yok (co.uk durduruldu, The Odds API anahtarı yok). Kasalar son bakiyelerde bekliyor |
| The Odds API | **beklemede** | Kullanıcı anahtar almadı; entegrasyon yapılmadı |
| API-Football | **kapalı** | Sorgu yok |
| Model performansı araştırması (madde 3) | **tamamlandı** | FINDINGS §17.1–17.2; H25 (favori sapması doğrulandı, keskinleştirme işe yaramadı) |
| Skor modelleri (madde 4) | **tamamlandı** | Poisson, DC, Bivariate, NB, diagonal, DC+ölçek; hiçbiri karar kuralını geçmedi; aktif model değişmedi (H26) |
| Avrupa kupaları (madde 5) | **kısmen** | Turnuva/aşama/sezon/güç/rövanş kırılımları geliştirmede; ev açığı geliştirmede yok (H28 ileriye dönük); aktif değil |
| Yeni değişkenler (madde 6) | **tamamlandı (mevcut veriyle)** | Teknik direktör değişikliği (H27) eklendi; diğerleri önceki bölümlerde sınanmıştı (FINDINGS §17.6). Kadro/sakatlık: veri yok |
| Mühürlü setler | **değişmedi** | C ve F mühürlü |

## 19. İyileştirme turu — 16 Aralık 2026

| İş | Durum |
|---|---|
| The Odds API anahtarı (ODDS_API_KEY) | **Çalışıyor** — Yunanistan ve League Two oranları geldi; aylık 450 kredi tavanı, günlük dinamik sınır |
| Kapanış oranı görüntüsü + oran geçmişi (işçi `/odds/history`) | **Tamamlandı**, yayında |
| Oran geçmişi arşivi + CLV değerlendirmesi (`research/clv.py`, forward.yml) | **Tamamlandı**; sonuç **veri bekliyor** (≥300 seçenek) |
| Seçicilik: >5 puan iyimser seçenek ana liste/kupon dışı (H30) | **Tamamlandı** |
| Kalibre kasası fark aralığı 2–7 → 2–5 puan | **Tamamlandı** (H20 bölgesinden çıkarıldı) |
| H25b favoriye özel düzeltme | **Sınandı, pratik fayda yok** |
| Skor sapması düzeltmesi | H26'da sınanmıştı; yeni iş yok |
| Kadro/sakatlık verisi | **Beklemede** (izinli kaynak yok) |
| football-data.co.uk otomatik indirme | **Durduruldu** (kullanıcı kararı; izin e-postası taslağı hazır) |


## 20. Sanal kasa kuralları güncellemesi (30 Aralık 2026, kullanıcı onayı)
- **Alt eşiği:** Temkinli ve Kalibre 2,5/x,5 Alt seçeneklerini yalnızca model olasılığı ≥ %58 ise oynar. Gerekçe: 304 maçlık ileriye dönük
  günlükte model 2,5 Üst'e ortalama %51 verdi, gerçekleşme %56 (z≈1,6, henüz anlamlı değil). Strateji kuralıdır, model değişmedi.
- **Günlük toplam pay sınırı:** Temkinli ve Kalibre günde bakiyenin en fazla %10'unu riske eder; en yüksek olasılıklı bahisler tutulur.
- **Tekli–kupon çakışması:** Bir kasada açık ya da bugünkü kupona girmiş maç aynı kasada tekli olarak oynanmaz.
- Geçerlilik: 31 Aralık sabitlemesinden itibaren. Önceden sabitlenmiş seçimler ve sonuçlar değiştirilmedi.
- **H21 gölge modeli:** Ön kayıt (`research/preregistration_H21_shadow.md`) ara bakışı yasaklar; karşılaştırma 1.500 maçta ya da
  31 Mayıs 2027'de tek seferde yapılacak. 30 Aralık itibarıyla 249 değerlendirilebilir maç birikti (yalnızca sayı izlendi).
