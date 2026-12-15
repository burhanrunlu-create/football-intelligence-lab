# football-data.co.uk: kullanım koşulları, durum ve izin talebi

Son kontrol: 15 Aralık 2026 (sitenin kendi sayfaları okundu).

## Sitenin kuralları (aynen)

- `data.php`: "its use is intended for private individuals only, NOT commerical or data training products using automated bots/scrapers/AI."
- `contact.php`, *Fair data usage policy*:
  - "Use is intended for private individuals for personal betting and/or academic research interest and research ONLY,
    via manual download or at most light (twice per week maximum) automated download."
  - "If your intended use is for such a purpose, including the building of your own private, non-commericial tools using
    the data files, you do not have to ask permission."
  - "It is NOT intended for commerical or AI data training projects which may involve the use of automated bots/scrapers
    placing heavy data demands on the host server."
  - "if you are suspected of being an AI or using one to construct your request, you WILL NOT receive a response and
    should assume no permission is granted."
  - E-posta adresi sayfada görsel olarak veriliyor (metin olarak okunamadı); talep oradan gönderilmeli.

## Değerlendirme

| Konu | Durum |
|---|---|
| Kullanım amacı | Kişisel, ticari olmayan istatistiksel araştırma. Politikadaki "kendi özel, ticari olmayan araçlarınız" tanımına uyuyor. Yapay zekâ eğitimi yok |
| Önceki indirme sıklığı | **Sınırın üstündeydi:** 14–15 Aralık'a kadar her 3 saatte bir güncel sezon dosyaları + fixtures.csv (haftada 2'nin çok üstünde) |
| Şimdiki durum | **Otomatik indirme durduruldu** (15 Aralık, commit b0c5541). Yalnızca önceden indirilmiş önbellek okunuyor |
| Hazır seçenek | `research/fdco_fetch.py`: haftada en fazla 2 indirme oturumu (en az 3 gün arayla), yalnızca güncel sezon + fixtures.csv. Depo değişkeni `FDCO_DOWNLOAD=izinli` olmadan çalışmaz |
| Herkese açık yayın | Sitede (GitHub Pages) türetilmiş olasılıklar yanında **ham piyasa oranları** da gösterildi; depodaki günlük kesitlerde (snapshot.json) ve test verisinde (`tests/e2e/fixtures/*.csv`, 3 dosya) ham veri kopyası var. Politika yayın konusunda açık bir şey söylemiyor; "kişisel kullanım" kapsamını zorlayabilir |
| İzin talebi | Politika bu kullanım için izin gerekmediğini söylüyor. Yayın kısmı için netlik istenebilir; ancak site yapay zekâyla hazırlanmış taleplere yanıt vermeyeceğini yazıyor. Aşağıdaki taslağı **kendi sözlerinizle** yeniden yazıp göndermeniz önerilir |

### Mevcut tarihsel verinin kullanımı ve saklanması

- Önceden indirilmiş sezon dosyaları (`data/raw/`, depoda değil; yalnızca bulut ortamı ve GitHub Actions önbelleği) kişisel araştırma
  kapsamında kullanılmaya devam edebilir: politika kişisel araştırmayı açıkça kapsıyor.
- Yeniden dağıtılmamalı: `data/raw/` zaten `.gitignore` içinde. Depoda kalan ham kopyalar:
  - `tests/e2e/fixtures/E0_2526.csv`, `T1_2526.csv`, `fixtures.csv` (tarayıcı testinin girdisi) → küçültülmüş/sentetik test verisiyle değiştirilmesi önerilir.
  - `research/daily_tests/*/snapshot.json` ve `prospective-log` dalı: maç önü kayıtlarda piyasa oranı var. Bunlar mühürlü tahmin
    kayıtları olduğu için değiştirilmedi (değiştirmek SHA-256 mührünü bozar).
- Sitede ham oran göstermek yerine yalnızca türetilmiş değerler (piyasanın ima ettiği olasılık, model–piyasa farkı) gösterilebilir.

## İzin talebi e-postası (İngilizce taslak — göndermeden önce kendi sözlerinizle yazın)

**Subject:** Non-commercial personal research project – question on light automated downloads and published derived results

Hello,

I am a private individual running a small, non-commercial football statistics project as a personal research hobby.
I use your free CSV files (results, match statistics and closing/opening odds) to build and test my own simple
probability models (Elo and Poisson-type goal models) and to check how well they are calibrated compared with the market.
There is no commercial use, no paid product, no advertising, and the data is not used to train any AI model.

I read your fair data usage policy and want to stay within it. Could you confirm that the following is acceptable?

1. Automated download at most twice a week (current-season league files and fixtures.csv only), at least three days apart,
   with past seasons downloaded once and kept locally.
2. Publishing only derived results on a free personal web page (GitHub Pages): model probabilities, calibration and
   accuracy statistics, with a clear credit and link to football-data.co.uk. I would not republish your CSV files or
   raw odds tables.
3. Keeping the files I have already downloaded for personal research.

If any part of this is not acceptable, I will adjust it or stop. Thank you for maintaining such a useful resource.

Kind regards,
[your name]

---

Not: Bu taslak bir yapay zekâ asistanıyla hazırlandı. Sitenin politikası gereği kendi ifadenizle yeniden yazmanız gerekir.
