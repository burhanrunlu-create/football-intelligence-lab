# Ön kayıt: H21 (sezon içi gol hedefi) ve H20 (piyasadan iyimser seçenekler) — ileriye dönük gölge sınama

Yazıldı: 2026-12-14, sonuçlar görülmeden ÖNCE. Geliştirme kanıtı: `research/results/weekly_2026_12_14.json`.

## Neden mühürlü set açılmadı
- **H21** geliştirmede önceden yazılmış kuralı sağladı (BH q<0,05; 3/3 sezon; 3/3 lig grubu; −0,00113 log-loss ≥ 0,001 eşiği),
  ama etki beş büyük ligde ≈0 (−0,00016). Mühürlü F (yalnızca beş büyük lig, 657 maç) ve C (Süper Lig, 126 maç) bu adayı
  ayırt edecek güçte değil; v7 dersi (§5) gereği beklenen etkisi ölçülemeyecek bir aday için tek kullanımlık set harcanmaz.
  Etkinin bulunduğu liglerde kalan tek kullanılmamış veri 2026/27 sezonudur; H18/H19c'nin kendisi bu sezonun gollü
  görünümünden türetildiği için o veriyle yapılacak bir doğrulama seçim yanlılığı taşır. 2025/26 (15 lig) v5g onayında
  zaten kullanıldı ve yeniden kullanılamaz.
- **H20** piyasa oranını girdi olarak kullanır. Tarihsel oranların kayıt zamanı yok (Z5); bu yüzden tarihsel bir kilitli
  sette doğrulanamaz. İleriye dönük günlükte oranların `odds_known_by` zamanı kayıtlıdır.

## H21 gölge modeli (sabit, değiştirilmez)
- Toplam gol λ' = 0,5·(λ_ev + λ_dep) + 0,5·L*,  L* = (n·sezon içi lig ortalaması + 100·önceki sezon ortalaması)/(n + 100),
  n = o sezonda ligde oynanmış maç. w=0,5 ve k=100 geliştirme verisinin tamamında (2021/22–2024/25) seçildi.
- Kod: `futbol_lab/bulletin.py` (`SHADOW_H21_W`, `SHADOW_H21_K`), kayıt: bülten `maçlar[].gölge` ve günlük kör test
  `snapshot.json` `maçlar[].gölge`. Aktif seçenekleri, listeyi ve kuponları etkilemez.

## Değerlendirme (tek bakış)
- Veri: 2026-12-15 ve sonrası günlük kör test kesitlerinde **maç önü kayıt** türündeki, sonuçlanmış maçlar (sonradan üretilmiş
  kör tahminler hariç). Her maç bir kez (günün ilk kesiti).
- Ölçüt: 2,5 alt/üst log-loss (birincil), Brier (ikincil); fark = gölge − aktif v5g; hafta bloklu eşleştirilmiş bootstrap,
  tek yönlü %95 sınırlar (`evaluation.compare`). Piyasa (marjı silinmiş 2,5 oranı) referans olarak raporlanır.
- Zaman: ilk gerçekleşen — 1.500 değerlendirilebilir maç ya da 2027-05-31. Ara bakış yok; haftalık raporlar yalnızca maç
  sayısını izler, farkı göstermez.
- Karar: %90 aralığın üst sınırı < 0 ve gölge ECE ≤ 0,03 → **DAHA İYİ**: 2,5 alt/üst (ve aynı λ'yı kullanan 0,5/1,5/3,5 türleri,
  ayrıca ECE denetimiyle) için aktif modele alınması önerilir. Aksi halde v5g sürer. "Anlamlı kötüleşme yok" sonucu
  iyileşme sayılmaz (Z2).

## H20 ileriye dönük denetim
- Veri: aynı dönemde ana listedeki (oran ≥ 1,50) seçeneklerden model − piyasa > 5 puan olanlar.
- Ölçüt: ortalama (model olasılığı − gerçekleşme) ve (piyasa olasılığı − gerçekleşme), hafta bloklu bootstrap.
- Zaman: 300 seçenek ya da 2027-02-28, hangisi önce.
- Karar: model iyimserliğinin %95 alt sınırı > 0 ise, bu seçeneklerin ana listeden ve kuponlardan çıkarılması (ya da piyasa
  olasılığıyla gösterilmesi) KULLANICI KARARI olarak önerilir. Model olasılıkları değiştirilmez.
