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
