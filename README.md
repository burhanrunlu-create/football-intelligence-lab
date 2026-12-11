# Futbol Analiz Laboratuvarı

Maç sonucu olasılıklarını yalnızca maçtan önce bilinebilecek bilgilerle üreten ve
doğruluğu dürüstçe ölçen araştırma altyapısı. Ayrıntılı gereksinimler, kurallar,
futbol dinamikleri ve hipotezler: [requirements.md](requirements.md).

## Tarayıcıdan kullanım (kurulum gerekmez)

**Seçenek A — GitHub Pages (önerilen).** `main` dalına her gönderimde testler çalışır ve
uygulama şu adreste yayınlanır:

`https://burhanrunlu-create.github.io/football-intelligence-lab/`

İlk sefer için bir kez: GitHub'da depo → **Settings → Pages → Build and deployment → Source: GitHub Actions**.
Python kodu tarayıcıda (Pyodide) çalışır; yüklediğiniz CSV hiçbir sunucuya gönderilmez.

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

## Uygulamada ne var

| Bölüm | Ne yapar |
|---|---|
| Veri denetimi | 11 kritik hata (K01–K11) ve 5 uyarı (U01–U05) |
| Tahmin kapısı | Kritik hata varsa analiz edilebilirlik puanı ne olursa olsun tahmin üretilmez |
| Zaman denetimi | Oranların kayıt zamanı (`odds_known_at`) yoksa uydurulmaz; o oranlar modele girmez |
| Tahmin | Elo güç farkı + son 5 maç formu ile ev/beraberlik/deplasman olasılıkları |
| Sürüm karşılaştırması | Her sürüm yeni bir kilitli test setiyle; tolerans paylı "kötü olmama" testi |
| Anomali tespiti | Yakalama oranı, yanlış alarm oranı ve kesinlik birlikte; eşik ayrı veride seçilir |

## CSV biçimi

Zorunlu: `match_id, league, season, kickoff, home_team, away_team`
İsteğe bağlı: `home_goals, away_goals, odds_home, odds_draw, odds_away, odds_known_at`

## Doğrulama durumu

- 18 otomatik test (her kural için en az bir test) geçiyor.
- Tarayıcı uygulaması Chromium + Pyodide 0.27.2 (pandas 2.2.3) ile uçtan uca denendi.
- Tüm sayısal sonuçlar **sentetik veriden**; gerçek maç verisiyle henüz doğrulanmadı.
