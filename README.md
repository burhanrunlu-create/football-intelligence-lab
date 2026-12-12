# Futbol Analiz Laboratuvarı

Maç sonucu olasılıklarını yalnızca maçtan önce bilinebilecek bilgilerle üreten ve
doğruluğu dürüstçe ölçen araştırma altyapısı. Ayrıntılı gereksinimler, kurallar,
futbol dinamikleri ve hipotezler: [requirements.md](requirements.md).

## Tarayıcıdan kullanım (kurulum gerekmez)

**Seçenek A — GitHub Pages (önerilen).** `main` dalına her gönderimde testler çalışır ve
uygulama şu adreste yayınlanır:

`https://burhanrunlu-create.github.io/football-intelligence-lab/`

İlk sefer için bir kez: GitHub'da depo → **Settings → Pages → Build and deployment → Source: GitHub Actions**.
Site açıldığında hazır sonuçlar gelir; veri yüklemek, maç seçmek veya elle hesaplamak gerekmez.
Günün bülteni, parasız simülasyon kombinasyonları, skor tahminleri ve geçmiş performans GitHub Actions'ta her 3 saatte
`research/bulletin_run.py` ile otomatik üretilir ve `prospective-log` dalına zaman damgasıyla kaydedilir.
Menü: Ana Sayfa · Günün Bülteni · Simülasyon Kuponları · Canlı Analiz · Geçmiş Performans · Ayarlar (Araştırma Merkezi).
Yalnızca doğrulanmış sonuç türlerinin olasılıkları gösterilir (`research/results/selection_validation.json`,
`goal_calibration_confirm.json`). Canlı analiz için izinli ücretsiz bir veri kaynağı bağlı değildir; bu ekran bunu açıkça belirtir.
Araştırma Merkezi'ndeki eski araçlarda Python kodu tarayıcıda (Pyodide) çalışır; yüklenen CSV hiçbir sunucuya gönderilmez.

**Seçenek B — GitHub Codespaces.** Depo sayfasında **Code → Codespaces → Create codespace**.
Açılan tarayıcı terminalinde:

```bash
./serve.sh
```

Testler için:

```bash
pytest -q
```

Komut satırı (Codespaces içinde):

```bash
python -m futbol_lab demo > ornek.csv
```

```bash
python -m futbol_lab check ornek.csv --as-of 2025-03-28T00:00
```

```bash
python -m futbol_lab experiment ornek.csv --registry lockbox_registry.json
```

## Gerçek veriyle kullanım

Tarayıcı uygulamasında football-data.co.uk dosyaları doğrudan yüklenebilir. Örneğin Süper Lig için
`https://www.football-data.co.uk/mmz4281/2526/T1.csv` (2526 = 2025/26) gibi sezon dosyaları ve yaklaşan maçlar için
`https://www.football-data.co.uk/fixtures.csv` dosyası indirilip birlikte seçilebilir.

Araştırma betikleri (Codespaces terminalinde, `research/` klasöründen):

```bash
cd research && PYTHONPATH=.. python3 develop_t1.py
```

```bash
cd research && PYTHONPATH=.. python3 anomaly_t1.py
```

Güncel sonuçlar ve yorum: [research/FINDINGS.md](research/FINDINGS.md). Kilitli set defteri:
[research/lockbox_registry.json](research/lockbox_registry.json) (A açıldı; B ve C mühürlü).

## Otomasyon

| İş akışı | Ne zaman | Ne yapar |
|---|---|---|
| `ci-pages.yml` | Her push | Testleri çalıştırır; `main` üzerinde siteyi yayınlar |
| `promote.yml` | Geliştirme dalında testler geçince | Test edilen commit dalın sonuysa ve `main` onun atasıysa `main`'i **yalnızca ileri sararak** günceller, ardından yayını başlatır. Geçmiş yeniden yazılmaz; ileri sarma mümkün değilse durur ve hata verir |
| `forward.yml` | Her 3 saatte | Yaklaşan maçlar için tahminleri gerçek zaman damgasıyla `prospective-log` dalına ekler, günün bültenini üretir, sonuçlananları (canlı kayıtlar dahil) puanlar |
| `worker-deploy.yml` | `main`'de `worker/` değişince | Canlı veri işçisini Cloudflare'e yayınlar (depoda `CLOUDFLARE_API_TOKEN` gizli değişkeni yoksa atlar) |
| Cloudflare işçisi `futbol-lab-canli` | Her 5 dakikada | API-Football ücretsiz paketinden (günde 100 sorgu) maç saatlerinde canlı skor, olay, istatistik ve sakatlık verisini alır; canlı olasılıkları hesaplar. Anahtar yalnızca Cloudflare'de gizli değişken `APISPORTS_KEY` olarak durur |

## Uygulamada ne var

| Bölüm | Ne yapar |
|---|---|
| Veri denetimi | 11 kritik hata (K01–K11) ve 6 uyarı (U01–U06; U06 = hükmen sonuç) |
| Tahmin kapısı | Kritik hata varsa analiz edilebilirlik puanı ne olursa olsun tahmin üretilmez |
| Zaman denetimi | Oranların kayıt zamanı (`odds_known_at`) yoksa uydurulmaz; o oranlar modele girmez |
| Tahmin | Lig bazında yürürlükteki sürümle ev/beraberlik/deplasman olasılıkları (Süper Lig: v1 güç farkı; beş büyük lig: v8 = güç farkı + isabetli şut payı + bitiricilik şansı ile gol modelinin ortalaması; ikinci ligler: sınanmamış varsayılan v1) |
| Sürüm karşılaştırması | Her sürüm yeni bir kilitli test setiyle; tolerans paylı "kötü olmama" testi |
| Anomali tespiti | Yakalama oranı, yanlış alarm oranı ve kesinlik birlikte; eşik ayrı veride seçilir |

## CSV biçimi

Zorunlu: `match_id, league, season, kickoff, home_team, away_team`
İsteğe bağlı: `home_goals, away_goals, odds_home, odds_draw, odds_away, odds_known_at`

## Doğrulama durumu

- 46 otomatik Python testi ve bir gerçek tarayıcı testi (8 ekranın hepsi, maç analizi ve canlı hesaplayıcı dahil) geçiyor.
- Tarayıcı uygulaması Chromium + Pyodide 0.27.2 (pandas 2.2.3) ile sentetik ve gerçek Süper Lig dosyalarıyla uçtan uca denendi.
- Dört ön kayıtlı kilitli set değerlendirmesi yapıldı: Süper Lig'de v3 reddedildi, v4 belirsiz (v1 yürürlükte); beş büyük ligde önce v6 (set D), ardından v8 (set E) daha iyi çıktı ve yürürlüğe alındı.
- Güncel durum ve sıradaki işler: `STATUS.md`. Araştırma bulguları: `research/FINDINGS.md`. Hipotezler: arayüzdeki "Araştırma hipotezleri" ekranı.
- Ek veri: StatsBomb açık verisi (2015/16, beş lig; ticari olmayan araştırma için atıfla serbest) maç içi analizler için `research/statsbomb.py` ile indirilir, ham hali depoya konmaz.
