# Futbol Analiz Laboratuvarı — Gereksinimler

Sürüm: 0.3 · Tarih: 2026-12-12 · Durum: Süper Lig gerçek verisiyle ilk ön kayıtlı değerlendirme yapıldı (bkz. research/FINDINGS.md)

## 1. Amaç

Maç sonucu olasılıklarını, **yalnızca maçtan önce gerçekten bilinebilecek bilgilerle** ve
**dürüst biçimde ölçülmüş** bir doğrulukla üretmek. Asıl hedef "yüksek görünen bir skor"
değil; bir modelin gerçekten işe yarayıp yaramadığını, bir sonraki sürümün öncekinden
kötü olup olmadığını ve verinin tahmine uygun olup olmadığını güvenilir şekilde söyleyebilmek.

## 2. Terimler

| Terim | Bu projedeki anlamı |
|---|---|
| Kilitli test seti | Model geliştirme boyunca hiç bakılmayan, yalnızca bir karşılaştırma için **bir kez** açılan maç kümesi. |
| Tolerans payı (margin) | Yeni sürümün eskisinden "pratikte kötü değil" sayılması için kabul edilen en büyük kötüleşme; deneyden **önce** belirlenir. |
| Kötü olmama testi (non-inferiority) | Kötüleşmenin üst güven sınırı tolerans payının altında mı sorusunu yanıtlayan test. |
| RPS (sıralı olasılık skoru) | Ev/beraberlik/deplasman sırasını dikkate alan tahmin hatası. Düşük = iyi. |
| Analiz edilebilirlik puanı | Verinin zenginliğinin 0–100 arası özeti (tamlık, oran kapsamı, zaman bilgisi, geçmiş derinliği, uyarı yoğunluğu). |
| Kritik veri hatası | Varlığında üretilecek her tahmini güvenilmez kılan hata. |
| `known_at` / `odds_known_at` | Bir bilginin (ör. oranın) **gerçekten kaydedildiği an**. |
| Yakalama oranı | Gerçek hatalı satırların ne kadarının işaretlendiği (recall). |
| Yanlış alarm oranı | Temiz satırların ne kadarının boş yere işaretlendiği (false positive rate). |

## 3. Zorunlu kurallar (kodla zorlanır, testlerle doğrulanır)

| No | Kural | Uygulama | Test |
|---|---|---|---|
| Z1 | Aynı kilitli test seti farklı model sürümlerinde tekrar kullanılamaz; kısmen örtüşen set de kabul edilmez. | `evaluation.LockboxRegistry` — kalıcı defter, `LockboxReuseError` | `test_lockbox_cannot_be_reused`, `test_version_experiment_uses_fresh_lockbox`, `test_web_api_roundtrip` |
| Z2 | "Anlamlı kötüleşme bulunamadı" sonucu, kötüleşme olmadığının kanıtı sayılmaz. Karar ancak önceden belirlenmiş tolerans payına göre verilir; aksi halde sonuç **BELİRSİZ**'dir. | `evaluation.compare` (eşleştirilmiş, hafta bloklu bootstrap) | `test_noisy_small_sample_is_inconclusive_not_ok`, `test_tight_estimate_supports_non_inferiority`, `test_clear_degradation_detected` |
| Z3 | Anomali tespitinde yakalama oranı her zaman yanlış alarm oranı ve kesinlikle birlikte raporlanır. Eşik bir veri yarısında seçilir, başarı **diğer yarıda** ölçülür. | `anomaly.detection_metrics`, `pipeline.anomaly_experiment` | `test_anomaly_reports_both_rates` |
| Z4 | Kritik veri hatası, analiz edilebilirlik puanından bağımsız olarak tahmin üretimini durdurur. | `gate.prediction_gate`, `PredictionBlocked` | `test_single_critical_error_blocks_despite_high_score`, `test_gate_ignores_perfect_score_when_critical` |
| Z5 | Gerçek `known_at` bilgisi olmayan tarihsel veride bu bilgi uydurulmaz. Boş kalır, "bilinmiyor" olarak işaretlenir ve o oranlar varsayılan olarak model girdisi yapılmaz. | `features.build_features` (`odds_timing`), uyarı U03 | `test_missing_known_at_is_never_filled`, `test_analyzability_counts_unknown_timing` |
| Z6 | Özellikler yalnızca maçtan önce sonucu bilinir hale gelmiş maçlardan üretilir. Sonucun ne zaman bilindiği kayıtlı değilse kullanılan "başlama + 2s15dk" varsayımı **çıkarım** olarak etiketlenir, `known_at` alanına yazılmaz. | `features.build_features` | `test_features_use_only_prior_results` |
| Z7 | Kurulum ve kullanım tarayıcıdan yapılabilir; yerel bilgisayara kurulum gerekmez. | `web/` (Pyodide), GitHub Pages, Codespaces | Playwright ile uçtan uca denendi (sentetik ve gerçek Süper Lig dosyaları) |
| Z9 | İleriye dönük günlükte bir maç için yalnızca ilk tahmin geçerlidir; kayıt sonradan değiştirilmez, ara puanlara bakılarak sürüm değiştirilmez. | `research/forward_t1.py`, `prospective-log` dalı | `tests/test_forward.py` |
| Z10 | Mühürlü veri normalizasyon, özellik seçimi, anomali eşiği ve model kurma adımlarına sızmaz: mühürlü setin bulunduğu sezonun tamamı ve sonrası araştırmadan dışlanır. | `research/devdata.py` | `test_development_excludes_sealed_seasons` |
| Z8 | Kilitli set yalnızca önceden yazılıp commit'lenmiş bir ön kayıttan sonra açılır; sonraki sürümler için ayrılan setler mühürlenir. | `research/preregistration_*.md`, `LockboxRegistry.reserve` | `test_reserved_lockbox_only_opens_with_its_reservation` |

### 3.1 Kritik hatalar (tahmini durdurur)

K01 zorunlu sütun eksik · K02 kimlik alanı boş · K03 tekrarlanan maç numarası · K04 takım kendisiyle eşleşmiş ·
K05 başlama zamanı okunamıyor · K06 skorun yalnızca bir tarafı var · K07 negatif/tam sayı olmayan gol ·
K08 oynanmamış maçın skoru var (gelecek bilgisi sızması) · K09 oran maç başladıktan sonra kaydedilmiş ·
K10 oran ≤ 1.00 · K11 bir takım aynı gün iki maçta.

### 3.2 Uyarılar (puanı düşürür, tahmini tek başına durdurmaz)

U01 oynanmış maçın skoru yok · U02 oran eksik · U03 oran kayıt zamanı bilinmiyor · U04 bahis marjı 0.98–1.35 dışında · U05 toplam gol > 10.

## 4. Değerlendirme protokolü

1. Veri **zaman sırasına** göre bölünür: eğitim sezonları → kilitli set A → kilitli set B → …
2. Her sürüm karşılaştırması (yeni sürüm vs yürürlükteki sürüm) **hiç açılmamış** bir kilitli setle yapılır ve set deftere yazılır.
3. Açılmış bir set sonraki sürümler için eğitim verisine katılabilir, test için asla.
4. Ölçüler: RPS (birincil), log-loss (ikincil). Fark = yeni − eski; tek yönlü %95 sınırlar (gösterimde %90 aralık).
5. Kararlar: DAHA İYİ · KÖTÜLEŞME YOK (pay içinde) · KÜÇÜK KÖTÜLEŞME (pay içinde) · KÖTÜLEŞME · KÖTÜLEŞME (pratikte önemli) · BELİRSİZ.
6. Tolerans payları deneyden önce sabitlenir (varsayılan: RPS 0.002, log-loss 0.010). Sonuç görüldükten sonra pay değiştirilmez.
7. Aynı haftanın maçları bağımsız olmayabileceğinden bootstrap hafta blokları üzerinden yapılır.

## 5. Futbol dinamikleri ve araştırma hipotezleri

> **Önemli not:** Bu belge yazılırken önceki konuşmaların kayıtlarına bu çalışma ortamından
> erişilemedi. Aşağıdaki liste, futbol tahmin literatüründe yerleşik dinamiklerden derlenmiş
> **aday listedir**; önceki konuşmalarda alınan kararlarla karşılaştırılıp eksikler eklenmeli,
> uyuşmayanlar düzeltilmelidir. D12–D15 ve H9–H10 gerçek Süper Lig verisinde karşılaşılan
> durumlardan eklenmiştir. Durum sütunları gerçek veri sonuçlarına göre güncellenmiştir.

### 5.1 Modellenen / modellenmesi gereken dinamikler

| No | Dinamik | Durum |
|---|---|---|
| D1 | Ev sahibi avantajı; dönemsel değişimi (ör. seyircisiz maçlar) | Beş ligde doğrulandı: gerçekleşen ev avantajı seyircisiz 2020/21'de yaklaşık yarıya düştü. v5'te seyircisiz dönem için ayrı terim var (tarih aralığı yaklaşık bir varsayım) |
| D2 | Takım gücü zamanla değişir (transfer, teknik direktör, sakatlık) | Elo ile sürekli güncellenen güç; sezon geçişinde ortalamaya dönüş ayarı (`season_carry`) |
| D3 | Kısa dönem form ve ortalamaya dönüş | Son 5 maç puan/averaj farkı (v2); Süper Lig doğrulama sezonunda katkı sağlamadı |
| D4 | Gol sayıları düşük ve kesiklidir; düşük skorlarda bağımlılık (0-0, 1-1 sıklığı) | Henüz yok (Poisson / Dixon-Coles adayı) |
| D5 | Beraberlik olasılığı güçler yakınken artar | Lojistik modelde dolaylı; ayrı terim yok |
| D6 | Bahis piyasası güçlü bir referanstır; oranlar çok bilgi taşır | Yalnızca kayıt zamanı doğrulanmış oranlar kullanılabilir |
| D7 | Maç yoğunluğu ve dinlenme günü | Henüz yok |
| D8 | Sezon sonu motivasyon farkı (küme düşme / şampiyonluk / hedefsizlik) | Henüz modelde yok; anomali taramasında sezon sonu maçları piyasa–güç tutarsızlığı olarak öne çıktı |
| D9 | Ligden lige farklı gol ve ev avantajı düzeyi | Poisson modeli lig bazında ayrı kurulur; yürürlükteki sürüm lig bazında belirlenir |
| D10 | Yeni yükselen takımlar için az geçmiş bilgisi | `history_home/away`; başlangıç gücü ayarı (`promoted_start`: sabit / düşenlerin ortalaması) |
| D11 | Kırmızı kart, penaltı gibi maç içi olayların sonucu oynatması (tahmin edilemez gürültü) | Değerlendirmede gürültü kaynağı olarak kabul |
| D12 | Lig dışı olaylar: çekilen takımlar ve hükmen sonuçlar (Süper Lig 2022/23, deprem sonrası 29 maç) | Çıkarımla işaretlenir (U06); güç, form, eğitim ve değerlendirmeye girmez |
| D13 | Kulüp adı değişiklikleri / ligden uzun süre ayrılıp dönen takımlar (Erzurum BB → Erzurumspor) | Açık eşleme tablosu; dönen takım "yükselen takım" kuralıyla başlar |
| D14 | Veri kaynağının yapısı zamanla değişir (Süper Lig 2025/26'dan itibaren ortalama marj 1,064 → 1,082) | Anomali sinyalleri lig+sezon içinde ölçeklenir |
| D15 | Veri setinin başında tüm takımlar aynı güçle başlar (soğuk başlangıç) | İlk haftaların güç farkları güvenilmez; anomali ve değerlendirmede dikkate alınmalı |

### 5.2 Hipotezler

| No | Hipotez | Nasıl test edilir | Durum |
|---|---|---|---|
| H1 | Güç farkı (Elo) temelli model, sıklık tabanından daha iyidir. | Ön kayıtlı kilitli set | Gerçek veride kilitli setle test edilmedi (kilitli set A v3–v1 için kullanıldı) |
| H2 | Form bilgisi, güç farkının üzerine anlamlı katkı sağlar. | Ön kayıtlı kilitli set, v2 vs v1 | Süper Lig doğrulama sezonunda form eklemek RPS'i kötüleştirdi (0,2099 > 0,2084); kilitli setle test edilmedi |
| H3 | Ev avantajı dönemsel olarak değişir ve sabit kabul etmek tahmini bozar. | Dönemsel ev avantajı terimli sürüm vs sabit; yeni kilitli set | Değişim geliştirme verisinde açıkça görülüyor; seyircisiz dönem teriminin tek başına tahmine katkısı küçük (≈0,0001–0,0002 RPS). Ev avantajını daha hızlı izleyen terim (v7) dört geliştirme sezonunda ±0,00005 RPS etki gösterdi; kilitli set harcanmadı. Bulgu: değişim gerçek ama tahmin isabetine yansımıyor |
| H4 | Zamanı doğrulanmış piyasa oranları model doğruluğunu artırır; zamanı bilinmeyenlerle elde edilen kazanç sızıntı kaynaklı olabilir. | Yalnızca `odds_known_at` dolu dönemde, oranlı vs oransız sürüm | Açık: mevcut kaynakta kayıt zamanı yok. Referans olarak piyasa, modellerden ≈0,006–0,008 RPS daha iyi |
| H5 | Düşük skor bağımlılığı modellenirse beraberlik tahmini iyileşir. | Dixon-Coles düzeltmeli Poisson vs düzeltmesiz | Süper Lig doğrulama sezonunda desteklenmedi (ρ = −0,08 RPS'i iyileştirmedi) |
| H6 | Dinlenme günü farkı sonucu etkiler. | Dinlenme farkı özelliği eklenmiş sürüm | Açık |
| H7 | Analiz edilebilirlik puanı düşük maçlarda model hatası yüksektir. | Puan dilimlerine göre RPS | Açık |
| H8 | Anomali dedektörü, kabul edilebilir yanlış alarm bütçesinde (≤ %1) veri giriş hatalarının çoğunu yakalar. | Bağımsız yarıda yakalama/yanlış alarm | Süper Lig (kilitli olmayan sezonlar, bağımsız yarı): yakalama %80,6, yanlış alarm %0,41, kesinlik %86,2. Ev/deplasman oranı yer değişimi en zayıf tür |
| H9 | Yükselen takımı düşenlerin ortalama gücüyle başlatmak ve Elo ayarlarını değiştirmek (v3) tahmini iyileştirir. | Ön kayıtlı kilitli set A (2023/24+2024/25), v3 vs v1 | **Reddedildi:** v3 kötüleşme (RPS +0,0018, %90 aralık [0,0004; 0,0033]). Doğrulamadaki iyileşme aşırı ayar kaynaklıydı |
| H11 | Zaman ağırlıklı, gol sayısına dayalı Poisson modeli (v4), Elo tabanlı v1'den iyidir. | Ön kayıtlı kilitli set B (2025/26), v4 vs v1 | **BELİRSİZ:** RPS +0,0021, %90 aralık [−0,0020; +0,0062]. v1 yürürlükte; tek sezonluk set yetersiz güçte |
| H12 | Güç farkı (v1) ile gol sayısına dayalı modelin (v5) eşit ağırlıklı ortalaması (v6) v1'den iyidir. | Ön kayıtlı beş lig kilitli set D (3504 maç) | **Desteklendi:** RPS −0,00069 [−0,00122; −0,00014]; log-loss da daha iyi. v6 beş ligde yürürlükte |
| H13 | v8 = ½(v1s + v5), v1s = güç farkı + isabetli şut payı + bitiricilik şansı, v6'dan iyidir. | Ön kayıtlı beş lig kilitli set E (1752 maç) | **Desteklendi:** RPS −0,00065 [−0,00122; −0,00007]. v8 beş ligde yürürlükte |
| H14+ | Form pencereleri, rakibe göre düzeltilmiş form, mekân formu, dinlenme, yoğunluk, sezon evresi, puan durumu, ilk/ikinci yarı, gol zamanlaması, skor durumu reaksiyonu, kırmızı kart, rotasyon, oyun stili, taktik eşleşme, canlı model, benzer maç motoru, görüş ayrılığı, kalibrasyon, ligler arası genellenebilirlik | Geliştirme verisi / StatsBomb 2015/16 | Tam liste ve güncel durumlar: `research/results/hypotheses.json` (arayüzde "Araştırma hipotezleri" ekranı) |
| H15 | Aynı gün oynanan maçların sonuçları birbirine bağlıdır; kupon olasılığı bağımsızlık varsayımıyla yanlış hesaplanır. | Geliştirme verisi, 21 lig ≤2024/25, piyasa artıkları | **Desteklenmedi:** |ρ| < 0,01 (aralıklar 0'ı içeriyor veya ≤0,009). Ölçülen aralık kupon olasılığına yansıtılıyor |
| H16 | Dinlenme farkı (lig maçları arası gün) piyasanın fiyatladığının ötesinde sonuca etki eder. | Geliştirme verisi, 21 lig ≤2024/25, BH düzeltmeli 8 test | **Belirsiz:** 1/8 anlamlı (2,5 üst +1,8 puan, ev 1–2 gün daha az dinlenmiş), monoton değil; kupa maçları kaynakta yok (vekil ölçüt). Modele eklenmedi; bağımsız test bekliyor |
| H17 | Model piyasadan belirgin iyimser olduğunda (>5 puan) fazla iyimserdir; piyasa bizde olmayan bilgiyi (kadro, sakatlık) fiyatlar. | Kör test 12–13 Ara: 57 tahmin, sapma +22 puan, BH q=0,013 | **Geliştirmede destekleniyor (14.12, H20a):** 21 lig 2022/23–2024/25, 9.314 seçenek: model 0,428, piyasa 0,344, gerçekleşme 0,337 (BH q<0,001, 3/3 sezon). Piyasa girdisi (Z5) → ileriye dönük denetim, ön kayıt `preregistration_H21_shadow.md` |
| H18 | Model maç başı gol beklentisini düşük tahmin ediyor; "üst" tarafı sistematik olarak daha sık gerçekleşiyor. | Kör test 12–13 Ara: 2,5 üst %62 (model %57, n=56), 2,5 alt %51 (model %54, n=47), 3,5 alt %62 (model %70, n=101); iki günün gol ortalaması 2,94 ve 3,52 | **Aralık etkisi desteklenmedi (14.12):** geliştirmede Aralık v5g p−y −0,013 [−0,027; +0,004], q=0,20, sezonlar arası işaret tutarsız. Gol düzeyi sorunu H21 olarak sınandı |
| H19 | Gol (alt/üst) tahmininde kullanıcı kontrol listesi ek bilgi taşır: (a) ev sahibinin iç sahadaki, deplasmanın dış sahadaki gol ortalamaları (atılan + yenilen), (b) son 5 maçın toplam golleri, (c) v5g'nin toplam gol beklentisini ÖNCEKİ sezon lig ortalamasına çekmesi bu sezon gollü liglerde golü düşük tahmin ettiriyor olabilir (H18 ile bağlantılı), (d) eksik forvet/defans oyuncusu. | Kullanıcı önerisi, 13 Ara | **(a),(b) H22 olarak, (c) H21 olarak sınandı (14.12):** (c) kuralı sağladı → gölge; (a) mekân −0,00067, (b) son 5 −0,00017 log-loss, anlamlı ama pratik eşik (0,001) altında; (d) veri yok |
| H20 | (H17'den) Model piyasadan >5 puan iyimserken fazla iyimserdir; model olasılıkları piyasaya log-doğrusal karışımla çekilirse 1X2 RPS ve 2,5 alt/üst log-loss iyileşir. | Geliştirme, 21 lig 2022/23–2024/25, kayan ayar, BH (11 test) | **Destekleniyor, ama kazanım tamamen piyasadan:** seçilen model ağırlığı her sezonda 0; 1X2 RPS −0,0047, alt/üst log-loss −0,0086 (karışım = piyasa). Model piyasaya bilgi eklemiyor. Z5 nedeniyle tarihsel kilitli sette sınanamaz → ileriye dönük denetim (ön kayıt) |
| H21 | (H18 + H19c) v5g toplam gol büzme hedefi olarak önceki sezon yerine sezon içi lig ortalaması (önceki sezonla n/(n+100) karışımı, w=0,5) 2,5 alt/üst tahminini iyileştirir. | Geliştirme, aynı tasarım | **Gölge model:** log-loss −0,00113 [−0,00164; −0,00063], 3/3 sezon, 3/3 lig grubu (beş büyük ligde ≈0). Mühürlü set açılmadı (F/C güçsüz; 2026/27 hipotezin kaynağı). İleriye dönük ön kayıtlı test: 1.500 maç ya da 31.05.2027 |
| H22 | (H19a,b) Ev sahibinin iç sahadaki / deplasmanın dış sahadaki toplam gol ortalaması ve son 5 maç toplam golü, yeniden kalibre edilmiş v5g'ye ek bilgi katar. | Geliştirme, aynı tasarım | **Anlamlı, pratik değil:** mekân −0,00067, son 5 −0,00017, ikisi −0,00066 log-loss (q<0,05, 3/3 sezon); pratik eşik 0,001'in altında → aktif modele alınmadı. H21 ile birleşimi ileride aday |
| H23 | Avrupa kupalarında takımın lig içi gücü, ülke (lig) gücüne ek bilgi taşır | Ligler arası model, 15 Ara | **Doğrulandı (bağımsız test 2023/24–2025/26, 1127 maç):** RPS −0,0082, %95 [−0,0126, −0,0038]; üç sezonda da aynı yön. Ön kayıt `research/preregistration_euro.md`. Aktif değil. |
| H24 | Takımın Avrupa'ya özgü (lig dışı) düzeltmesi ek bilgi taşır | Ligler arası model, 15 Ara | **Belirsiz:** RPS +0,0003, %95 [−0,0020, +0,0025]. Kullanılmaz. |
| H25 | Model güçlü favorilerin kazanma olasılığını düşük tahmin eder. | Kör test 12–14 Ara (33 maç) + geliştirme 10.628 maç | **Sapma doğrulandı, düzeltme işe yaramadı:** piyasa ≥%60 favorilerde model −4,8 puan (piyasa −3,3); genel keskinleştirme üssü 1,0 seçildi (fayda yok). Favoriye özel düzeltme ayrı ön kayıtla aday |
| H26 | Skor isabetinin düşüklüğü Poisson varsayımından kaynaklanır; Dixon-Coles / Bivariate / Negative Binomial / diagonal model daha iyidir. | Geliştirme 2023/24–2024/25, 13.920 maç | **Desteklenmedi:** en iyi fark −0,0008 log-loss (pratik eşik −0,002); en olası skor isabeti %12,5 = ortalama olasılığı (kalibre). Beraberlik ~1,5 puan düşük, ≤1 gol ~2 puan yüksek |
| H27 | Teknik direktör değişikliği sonrası ilk 5 maç modelin ve piyasanın ötesinde bilgi taşır. | Wikipedia 6 lig 2021/22–2024/25, 1.138 maç | **Pratik fayda yok:** puan/maç 1,166 gerçek, 1,182 model, 1,201 piyasa; log-loss farkı ±0,0001 |
| H28 | Avrupa kupası testindeki ev galibiyeti açığı 2024/25 lig aşaması formatından kaynaklanır. | Geliştirmede açık yok (0,451/0,449) | **Sınanacak:** ileriye dönük gölge kayıtla (19 Ocak'tan itibaren); test verisinde ayar yapılmadı |
| H25b | Yalnızca modelin kendi favorisine (≥%60) uygulanan küçük logit düzeltmesi tahmini iyileştirir. | Ön kayıtlı; δ=0,05, t=0,60 (2021/22–22/23'te seçildi) | **Desteklenmedi (pratik):** 3 sezonun üçünde de yön iyileşme, RPS −0,00007 [−0,00013, −0,00002] ama eşik (−0,0005) altında; modele eklenmedi |
| H29 | Model–piyasa farkının yönü, oranın kapanışa kadarki hareketini öngörür (kapanış oranı karşılaştırması, CLV). | İleriye dönük ölçüm kuruldu (The Odds API açılış + kapanış görüntüleri, bulletin/clv.json) | **Veri bekleniyor:** en az 300 hareket eden seçenek; yön uyumunun %95 alt sınırı > 0,5 ise beceri kanıtı sayılır |
| H30 | Model piyasadan >5 puan iyimserken seçenek ana listeye/kupona alınmamalı (H20'nin uygulaması). | H20a: 3 sezonun üçünde ≈9 puan fazla iyimserlik (16.213 seçenek) | **Uygulandı (filtre):** olasılıkları değiştirmez; ana liste, kupon ve Kalibre kasası eşiği 7→5 puan |
| H31 | İlk yarı gol modeli golü belirgin düşük tahmin ediyor (ileriye dönük 176 maç: İY 1,5 Üst model %35, gerçek %46; sabit tahminden kötü) | Açık. Geçmiş sezonlarda ilk yarı gol payı ve dağılımı (ör. sabit f_first yerine lig/sezon bazlı) test edilecek; doğrulanana kadar İY gol türleri listelere ve ek tercihlere girmez. |
| H10 | Basit güç farkı modeli piyasa olasılıklarına yakın doğrulukta olabilir. | Kilitli sette piyasa referansı | Desteklenmedi: v1 kapanış öncesi piyasadan ≈0,006 RPS geride |

## 6. İşlevsel gereksinimler

- F1 CSV yükleme (tarayıcıda), sentetik örnek veri (açıkça "gerçek değildir" etiketli).
- F2 Doğrulama raporu: kod, önem, açıklama, etkilenen satır, örnek maçlar.
- F3 Analiz edilebilirlik puanı ve bileşenleri.
- F4 Tahmin kapısı: izin/ret ve gerekçeleri.
- F5 Oynanmamış maçlar için ev/beraberlik/deplasman olasılıkları, geçmiş derinliği ve oran zamanı durumu ile.
- F6 Sürüm deneyi ve kilitli set defteri (tarayıcıda kalıcı; komut satırında JSON dosyası).
- F7 Anomali deneyi: eşik tablosu, seçilen eşik, bağımsız yarı sonuçları, hata türüne göre yakalama.
- F8 football-data.co.uk sezon ve fikstür dosyalarının doğrudan yüklenmesi (çoklu dosya, otomatik tanıma; fikstürden yalnızca sonuç verisi yüklenmiş ligler alınır).
- F10 İleriye dönük tahmin günlüğü: günlük otomatik çalışır, tahmin anını (`predicted_at`) gerçek kayıt zamanı olarak saklar; fikstür oranları için `odds_known_by` bir üst sınırdır. Kritik veri hatasında tahmin yazılmaz, çalıştırma "engellendi" olarak kaydedilir. Kapsam: Süper Lig, beş büyük lig ve beş ikinci lig (E1, SP2, I2, D2, F2). İkinci liglerde hiçbir sürüm sınanmadığı için varsayılan v1 kullanılır ve özette "sınanmadı" diye işaretlenir.
- F12 Yürürlükteki sürüm lig bazında belirlenir: yalnızca o ligi kapsayan ön kayıtlı bir kilitli set sonucu sürümü değiştirebilir.
- F11 Testleri geçen geliştirme commit'leri `main`'e yalnızca ileri sarma ile otomatik aktarılır; site otomatik güncellenir.
- F13 Ekranlar: veri ve tahmin, maç analizi (sürüm olasılıkları, görüş ayrılığı, maç öncesi özellikler, benzer maçlar, canlı model hesaplayıcı), model karşılaştırma, kör test geçmişi, veri kalitesi, veri kapsamı, araştırma hipotezleri, gelişim durumu.
- F14 Kör test günlüğü değerlendirmesi: RPS, Brier, log-loss, 1X2 isabeti, kalibrasyon; lig / takım / model / sürüm durumu / favori gücü kırılımları; fikstür kaynağında görünmediği için kaçırılan maçlar; her satırda veri özeti, kod sürümü, model ve sürüm durumu.
- F9 Mühürlü kilitli setler: gelecekteki ön kayıtlı değerlendirmeler için ayrılır; depodaki defter tarayıcıda da uygulanır.

## 7. İşlevsel olmayan gereksinimler

- Yalnızca numpy + pandas (tarayıcıda Pyodide ile çalışabilmesi için).
- Veri tarayıcıdan dışarı gönderilmez.
- Her kural için otomatik test; testler her gönderimde GitHub Actions'ta çalışır.

## 8. Bilinen sınırlamalar ve sonraki adımlar

- Gerçek veri: Süper Lig ve beş büyük lig (football-data.co.uk). Oranların kayıt zamanı ve başlama saatinin saat dilimi kaynakta yok.
- Sonuç bilinirlik zamanı çıkarımdır (başlama + 2s15dk); erteleme/uzatma gibi durumlar için kayıtlı zaman tercih edilmeli.
- Model basittir (lojistik regresyon). Poisson/Dixon-Coles, lig ayrımı, dinlenme ve motivasyon özellikleri sıradaki işlerdir.
- Kilitli set defteri tarayıcıda `localStorage`'da tutulur; tarayıcı verisi silinirse koruma kaybolur. Ekip kullanımında defter depoya (`lockbox_registry.json`) işlenmelidir.

## 9. Aşama 4 — hazır bülten deneyimi (2026-12-12)

- R4.1 Kullanıcı veri yüklemez, maç seçmez, model seçmez; site açılınca hazır sonuç görür.
- R4.2 Günün bülteni: erişilebilir kaynaktaki (football-data.co.uk) bütün ligler; yalnızca doğrulanmış sonuç türlerinin olasılıkları; doğrulanmamış türde olasılık üretilmez.
- R4.3 Her seçenek: karşılaşma, saat, tür, olasılık, gerçek piyasa oranı (yoksa "yok"), veriden üretilmiş gerekçe ve riskler, belirsizlik, veri yeterliliği, güncelleme zamanı.
- R4.4 Simülasyon kombinasyonları (en az 3 / 5 / 15 toplam oran), parasız; gerçek oran yoksa veya hedefe ulaşılamazsa üretilmez; birleşik olasılık, aralık, bağımlılık notu.
- R4.5 Canlı analiz: otomatik kaynak gerekir; yoksa açıkça "kaynak yok" denir, kullanıcıdan veri istenmez.
- R4.6 Filtreler: olasılık, lig, saat, tür, veri yeterliliği, belirsizlik, durum; varsayılan sıralama olasılık.
- R4.7 Geçmiş performans: tüm tahminler zaman damgasıyla ve değiştirilmeden; gün/hafta/ay/tüm; tekil, canlı, kombinasyon ayrı; %50–100 dilim kalibrasyonu.
- R4.8 Skor tahminleri: günde en fazla 5 maç; Poisson/Dixon–Coles karşılaştırması; en olası üç skor (maç sonu ve ilk yarı); birinci skor isabeti, ilk üç kapsama ve kalibrasyon ayrı ölçülür.
- R4.9 Menü: Ana Sayfa, Günün Bülteni, Simülasyon Kuponları, Canlı Analiz, Geçmiş Performans, Ayarlar (Araştırma Merkezi).
