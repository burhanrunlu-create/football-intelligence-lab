# Futbol veri kaynakları: yöntem, izin ve kapsam (12 Aralık 2026)

Kod lisansı ile veri lisansı ayrı şeylerdir: bir kazıyıcının MIT/GPL/PolyForm lisansı yalnızca **kodu** kapsar; topladığı
**veriyi** kullanma hakkı vermez. Veri hakkı kaynağın kullanım koşullarına ve robots.txt kurallarına bağlıdır.

## İncelenen açık kaynak projeler
| Proje | Site | Yöntem | Uç / sayfa | Veri | Kod lisansı | Veri izni |
|---|---|---|---|---|---|---|
| awelmisin/Mackolik-Api-Match-Scraper | Mackolik | İç JSON akışı (PHP) | `vd.mackolik.com/livedata?date=` | Fikstür, canlı skor/dakika, iddaa kodu | Lisans dosyası yok | **Yok** — robots.txt `anthropic-ai: Disallow /`, `*: Disallow /api/`; koşullar: "verilerin kopyalanması… kesinlikle yasaktır" |
| mahsuniguler/CSharp_Mackolik_Verileri | Mackolik arşiv | Selenium + HTML | `arsiv.mackolik.com/Genis-Iddaa-Programi` | Program, oranlar | Lisans dosyası yok | **Yok** (aynı koşullar) |
| mohammad-abbasi-sh/mackolik-mcp | Mackolik | MCP + iç JSON, Chrome TLS taklidi | `vd.mackolik.com/livedata`, `StandingHandler.aspx` | Canlı, İY, kırmızı kart, oran, puan durumu | PolyForm Noncommercial | **Yok**; README sitenin artık 403 verdiğini söylüyor; TLS taklidi engel aşmadır |
| ScraperFC, soccerdata, LanusStats, sofascore-wrapper | SofaScore, FotMob, FBref… | İç JSON / HTML / Playwright | `api/v1/...` | Şut, xG, kadro | GPL-3.0 / Apache-2.0 / – | SofaScore veri merkezi isteklerine 403 veriyor; FotMob ve Flashscore koşulları açıkça yasaklıyor |
| ESPN "gizli API" örnekleri | ESPN | Belgelenmemiş JSON | `site.api.espn.com/.../scoreboard` | Skor, dakika, temel istatistik | – | Resmî belge yok; Disney koşulları otomatik erişimi kısıtlıyor (doğrulanamadı) → kullanılmıyor |

## Yöntemler (yalnızca izinli kaynaklarla)
| Veri | Wikipedia API (HTML/wikitext) | Belgelenmiş JSON (OpenLigaDB, football-data.org) | Açık veri (openfootball CC0, StatsBomb) | RSS/XML | MCP | Tarayıcı otomasyonu |
|---|---|---|---|---|---|---|
| Günlük program | evet | evet | evet (openfootball) | hayır | yalnızca izinli kaynağı sarıyorsa | gerekmez |
| Biten maç sonucu | **evet (doğrulandı)** | evet (OpenLigaDB doğrulandı; football-data.org anahtar bekliyor) | evet, günler sonra | yalnızca başlık | 〃 | 〃 |
| Canlı skor + dakika | hayır | OpenLigaDB: yalnızca goller, dakika tahmini | hayır | hayır | 〃 | 〃 |
| İlk yarı sonucu | hayır | OpenLigaDB evet; football-data.org evet | hayır | hayır | 〃 | 〃 |
| Şut, isabetli şut, korner, xG | hayır | hayır (ücretsiz pakette) | StatsBomb: yalnızca tarihsel örnek | hayır | – | – |
| Kart, kadro, değişiklik | maç sayfalarında kısmen | ücretli paketler | StatsBomb tarihsel | hayır | – | – |
| Puan durumu | evet | evet | sonuçlardan hesaplanır | hayır | – | – |
| Geçmiş istatistik | yalnızca skor | yalnızca skor | StatsBomb olay verisi (tarihsel) + football-data.co.uk | hayır | – | – |

**Çalışma ortamı:** Wikipedia ve OpenLigaDB düz HTTP ile çalışır → hem Cloudflare Workers hem GitHub Actions. Tarayıcı
otomasyonu hiçbir izinli kaynak için gerekmiyor; kazıyıcılarda yalnızca engel aşmak için kullanılıyor (kullanılmaz).

## Wikipedia doğrulaması (küçük ölçekli, 2026/27 sezonu, 12 Aralık öncesi maçlar)
football-data.co.uk sezon dosyalarıyla karşılaştırma: 17 ligde **2.284 maç eşleşti, 2.284'ünde skor birebir aynı**
(eşleştirme düzeltmelerinden önce görülen 6 farkın tamamı ad eşleme hatasıydı: "Paris SG" ↔ "Paris FC" vb.).
Sınırlar: yalnızca maç sonu skoru; tabloda tarih yok (çift devreli ligde ev–deplasman çifti tektir; İskoçya ligleri bu
yüzden dışarıda); gönüllüler girer (maç sırasında güncellenebilir) → yalnızca başlamadan 2,5 saat sonrası kullanılır,
diğer kaynaklarla çapraz denetlenir, çelişki işaretlenir. Erişim: resmî MediaWiki API, açıklayıcı User-Agent, toplu
istek (2 istek / çalıştırma), 429'da bekleme. Lisans: CC BY-SA 4.0, kaynak gösterilir.

## football-data.org (v4, ücretsiz paket) — 15 Aralık 2026'da bağlandı

| Konu | Doğrulanan durum |
|---|---|
| Erişim | Anahtar yalnızca Cloudflare gizli değişkeni `FOOTBALL_DATA_ORG_KEY`; işçi (`worker/src/fdorg.js`) zamanlanmış çalışmada sorgular, sonucu KV'de tutar. Site, GitHub Actions ve ziyaretçiler yalnızca önbellekten okur (`/fd/status`, `/fd/matches`, `/fd/standings`, `/fd/season?comp=`) |
| Sorgu sınırı | Ücretsiz paket dakikada 10 istek. İşçi 5 dakikada en fazla 6 istek yapar; `X-Requests-Available-Minute` < 2 ise durur; 429'da 15 dk bekler; 401'de kendini kilitler. İlk gün: 19 istek, 0 hata |
| Kapsam (doğrulandı) | Premier League, Championship, Bundesliga, Serie A, La Liga, Ligue 1, Eredivisie, Primeira Liga, Şampiyonlar Ligi (2026/27 lig aşaması: 108 maç oynandı, 36 maç kaldı; sıradaki 19 Ocak 2027) |
| Kapsam dışı | Süper Lig, Belçika, Yunanistan, İskoçya, ikinci ligler (Championship hariç), Avrupa Ligi/Konferans Ligi, oranlar, şut/kart/korner, kadro |
| Güncellik | Fikstür güncel (−3…+6 gün). **Sonuçlar gecikmeli**: 15 Aralık 07:00'de 13 Aralık maçları "bitti", 14 Aralık maçları hâlâ "TIMED" (kaynak güncelleme damgası 14 Aralık 00:21 UTC). Kör testte ek doğrulama kaynağı olarak kullanılır; aynı gün sonuç vermez |
| Kullanım | Fikstür (fixtures.csv ile birleşik; fixtures.csv alınamazsa tek kaynak), sezon dosyasında olmayan son sonuçlar, puan durumu karşılaştırması, kör test sonuç kaynağı, Şampiyonlar Ligi fikstür/sonuçları (tahmin üretilmez: ligler arası doğrulanmış model yok) |
| Çelişki denetimi | Başlama saati farkı > 15 dk ve aynı maç sayısında farklı puan raporlanır. İlk denetim: Premier League 20/20, Bundesliga 18/18 tutarlı; Championship'te Southampton co.uk sonuçlarına göre 36, football-data.org'a göre 32 puan (muhtemelen puan silme cezası; doğrulanmadı) |
| Ad eşleme | Lig düzeyinde birebir (`results_feed.team_map` + bilinen farklar); PL 20/20, Championship 24/24 eşlendi. Eşlenemeyen takımın maçı kullanılmaz |

## Oran ve canlı veri araştırması — 15 Aralık 2026

Sağlayıcı sayfaları bu ortamdan açılamadı (the-odds-api.com, espn.com ağ izninde yok); bilgiler sağlayıcının kendi alan adındaki arama sonucu alıntılarından. "Doğrulanmadı" işaretlileri yalnızca üçüncü taraflar söylüyor.

| Kaynak | Ne sağlar | Ücret / sınır | Otomatik kullanım | Durum |
|---|---|---|---|---|
| The Odds API | Maç öncesi oranlar (h2h, totals); Süper Lig, Yunanistan, Belçika, İskoçya, Eredivisie, Portekiz, Championship, 2. Bundesliga, Serie B, LaLiga 2, ŞL, AL, KL (Ligue 2 doğrulanmadı). `/scores` yalnızca skor | Ücretsiz 500 kredi/ay; `/odds` = bölge × pazar başına 1 kredi (lig başına, maç başına değil). Geçmiş oranlar ücretli | API ürünün amacı; türetilmiş değerlerin gösterilmesi açıkça serbest; veriyi yeniden dağıtmak yasak. Ham oran tablosunu herkese açık sitede göstermek doğrulanmadı | Kayıt kullanıcıda (e-posta; kart istenmediği doğrulanmadı). 15 lig × 2 pazar günde bir = ~900 kredi/ay → sınırı aşar; h2h günde bir (~450) ya da maç günü öncesi h2h+totals sığar |
| football-data.co.uk | Geçmiş sonuç + oranlar, haftada iki kez fixtures.csv | Ücretsiz | Sayfa: "bireyler için; ticari veya otomatik bot/kazıyıcı/yapay zekâ kullanan veri eğitim ürünleri için değil" (data.php, 15 Ara okundu) | Kullanılıyor; indirme sıklığı azaltıldı. Sürdürmek kullanıcının kararı; sahibinden izin istenebilir |
| OddsPortal | Oran arşivi | — | Koşullar otomatik isteği ve kazımayı yasaklıyor | Kullanılmaz |
| Betfair Exchange API | Borsa fiyatları (gecikmeli anahtar ücretsiz) | Betfair hesabı gerekir; Türkiye'de lisanslı değil | Resmî API | Kullanılmaz |
| ESPN (site.api.espn.com) | Canlı skor, dakika, olaylar | Belgesiz | Disney koşulları otomatik erişimi yasaklıyor | Kullanılmaz |
| LiveScore | — | API yok | Koşullar veri madenciliğini yasaklıyor | Kullanılmaz |
| Sportmonks ücretsiz | Canlı skor, olaylar, kadro, istatistik | Yalnızca Danimarka Superliga + İskoçya Premiership | Resmî API, serbest | Kapsam dar; 5 lig seçimi ~29 €/ay (ücretli, kullanıcı kararı) |
| openfootball | Fikstür ve sonuçlar, Avrupa kupaları dahil | Ücretsiz, kamu malı | Serbest | Avrupa kupası araştırmasında kullanıldı |
| StatsBomb açık veri | Tarihsel olay verisi, gerçek xG | Ücretsiz, ticari olmayan kullanım + atıf | Serbest | Canlı model yeniden oynatmalarında kullanılıyor |

Sonuç: Süper Lig dahil hedef liglerin çoğu için izinli, ücretsiz ve dakika/olay veren canlı kaynak bulunamadı.
