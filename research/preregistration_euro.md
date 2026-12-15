# Ön kayıt: Avrupa kupaları için ligler arası güç modeli

Kayıt: 2026-12-15, bağımsız test açılmadan önce. Kod: `research/euro_crossleague.py` (SHA-256 ilk 16: 4bdc2a528fd858ed).

## Veri
- Avrupa kupaları: openfootball/champions-league (kamu malı). Şampiyonlar Ligi 2016/17–2025/26, Avrupa Ligi ve Konferans Ligi 2020/21–2024/25. 90 dakika skoru.
- Lig verisi: football-data.co.uk 11 üst lig, 2017/18–2025/26. Mühürlü 2026/27 sezonu `devdata.development` ile dışarıda (C ve F setleri etkilenmez).
- Piyasa oranı yok: piyasa karşılaştırması yapılamaz.

## Bölme
- Isınma: 2016/17–2017/18 (puanlanmaz).
- Ayar/geliştirme: 2018/19–2022/23 (1386 maç). Bütün parametreler yalnızca burada seçildi (ızgara araması, RPS).
- Bağımsız test: 2023/24–2025/26. Bu ön kayıttan sonra BİR kez açılır; sonuca göre parametre değiştirilmez.

## Dondurulmuş parametreler (geliştirme sonucu)
- M1 ülke gücü: H=40, θ=80, KL=24
- M2 lig içi güç + ülke gücü: H=60, θ=100, KL=24, s=1.25
- M3 M2 + takımın Avrupa düzeltmesi: H=60, θ=100, KL=16, s=1.0, KE=20

## Hipotezler ve karar kuralları
- **Birincil (H23):** Lig içi güç, ülke gücüne ek bilgi taşır: test setinde RPS(M2) − RPS(M1) < 0 ve %95 önyükleme aralığının üst ucu < 0.
  Aralık 0'ı içerirse sonuç "belirsiz" sayılır (kötüleşme/iyileşme yokluğu kanıtı sayılmaz).
- **İkincil (H24):** Takımın Avrupa'ya özgü düzeltmesi ek bilgi taşır: RPS(M3) − RPS(M2) < 0, aynı aralık kuralı.
- Pratik eşik: 0,003 RPS'den küçük iyileşmeler istatistiksel olarak anlamlı olsa da "pratikte küçük" diye raporlanır.
- Sezonlara göre yön tutarlılığı ayrıca raporlanır.

## Kullanım kuralı
Test sonucu ne olursa olsun bu model bu aşamada aktif tahmin üretmez. Olumlu sonuç, Şampiyonlar Ligi maçları için
ileriye dönük gölge kayda (maç öncesi zaman damgalı) alınma gerekçesi olur; aktifleşme ancak o kayıtların değerlendirilmesinden sonra.
