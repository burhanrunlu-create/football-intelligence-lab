# Futbol Analiz Laboratuvarı — Gereksinimler

Sürüm: 0.1 · Tarih: 2026-12-11 · Durum: altyapı uygulandı, gerçek veriyle doğrulama bekleniyor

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
| Z7 | Kurulum ve kullanım tarayıcıdan yapılabilir; yerel bilgisayara kurulum gerekmez. | `web/` (Pyodide), GitHub Pages, Codespaces | Playwright ile uçtan uca denendi (bkz. README) |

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
> uyuşmayanlar düzeltilmelidir. Hiçbir hipotez henüz gerçek veriyle test edilmemiştir;
> sentetik veriyle yapılan denemeler yalnızca altyapının çalıştığını gösterir.

### 5.1 Modellenen / modellenmesi gereken dinamikler

| No | Dinamik | Durum |
|---|---|---|
| D1 | Ev sahibi avantajı; dönemsel değişimi (ör. seyircisiz maçlar) | Elo'da sabit ev avantajı var; dönemsel değişim henüz modellenmedi |
| D2 | Takım gücü zamanla değişir (transfer, teknik direktör, sakatlık) | Elo ile sürekli güncellenen güç |
| D3 | Kısa dönem form ve ortalamaya dönüş | Son 5 maç puan/averaj farkı (v2) |
| D4 | Gol sayıları düşük ve kesiklidir; düşük skorlarda bağımlılık (0-0, 1-1 sıklığı) | Henüz yok (Poisson / Dixon-Coles adayı) |
| D5 | Beraberlik olasılığı güçler yakınken artar | Lojistik modelde dolaylı; ayrı terim yok |
| D6 | Bahis piyasası güçlü bir referanstır; oranlar çok bilgi taşır | Yalnızca kayıt zamanı doğrulanmış oranlar kullanılabilir |
| D7 | Maç yoğunluğu ve dinlenme günü | Henüz yok |
| D8 | Sezon sonu motivasyon farkı (küme düşme / şampiyonluk / hedefsizlik) | Henüz yok |
| D9 | Ligden lige farklı gol ve ev avantajı düzeyi | Lig bazında ayrım henüz yok |
| D10 | Yeni yükselen takımlar için az geçmiş bilgisi | `history_home/away` ile görünür; puanda "geçmiş derinliği" |
| D11 | Kırmızı kart, penaltı gibi maç içi olayların sonucu oynatması (tahmin edilemez gürültü) | Değerlendirmede gürültü kaynağı olarak kabul |

### 5.2 Hipotezler

| No | Hipotez | Nasıl test edilir | Durum |
|---|---|---|---|
| H1 | Güç farkı (Elo) temelli model, sıklık tabanından daha iyidir. | Kilitli set A, RPS kötü olmama/üstünlük | Altyapı hazır, gerçek veri bekleniyor |
| H2 | Form bilgisi, güç farkının üzerine anlamlı katkı sağlar. | Kilitli set B, v2 vs v1 | Altyapı hazır; sentetik veride BELİRSİZ |
| H3 | Ev avantajı dönemsel olarak değişir ve sabit kabul etmek tahmini bozar. | Dönemsel ev avantajı terimli sürüm vs sabit; yeni kilitli set | Açık |
| H4 | Zamanı doğrulanmış piyasa oranları model doğruluğunu artırır; zamanı bilinmeyenlerle elde edilen kazanç sızıntı kaynaklı olabilir. | Yalnızca `odds_known_at` dolu dönemde, oranlı vs oransız sürüm | Açık (veri gerektirir) |
| H5 | Düşük skor bağımlılığı modellenirse beraberlik tahmini iyileşir. | Dixon-Coles sürümü vs v2, beraberlik kalibrasyonu | Açık |
| H6 | Dinlenme günü farkı sonucu etkiler. | Dinlenme farkı özelliği eklenmiş sürüm | Açık |
| H7 | Analiz edilebilirlik puanı düşük maçlarda model hatası yüksektir. | Puan dilimlerine göre RPS | Açık |
| H8 | Anomali dedektörü, kabul edilebilir yanlış alarm bütçesinde (≤ %1) veri giriş hatalarının çoğunu yakalar. | Bağımsız yarıda yakalama/yanlış alarm | Sentetik veride bütçe aşıldı (%1.57); gerçek veriyle yeniden ölçülmeli |

## 6. İşlevsel gereksinimler

- F1 CSV yükleme (tarayıcıda), sentetik örnek veri (açıkça "gerçek değildir" etiketli).
- F2 Doğrulama raporu: kod, önem, açıklama, etkilenen satır, örnek maçlar.
- F3 Analiz edilebilirlik puanı ve bileşenleri.
- F4 Tahmin kapısı: izin/ret ve gerekçeleri.
- F5 Oynanmamış maçlar için ev/beraberlik/deplasman olasılıkları, geçmiş derinliği ve oran zamanı durumu ile.
- F6 Sürüm deneyi ve kilitli set defteri (tarayıcıda kalıcı; komut satırında JSON dosyası).
- F7 Anomali deneyi: eşik tablosu, seçilen eşik, bağımsız yarı sonuçları, hata türüne göre yakalama.

## 7. İşlevsel olmayan gereksinimler

- Yalnızca numpy + pandas (tarayıcıda Pyodide ile çalışabilmesi için).
- Veri tarayıcıdan dışarı gönderilmez.
- Her kural için otomatik test; testler her gönderimde GitHub Actions'ta çalışır.

## 8. Bilinen sınırlamalar ve sonraki adımlar

- Gerçek maç verisi yok; tüm sayısal sonuçlar sentetik veriden.
- Sonuç bilinirlik zamanı çıkarımdır (başlama + 2s15dk); erteleme/uzatma gibi durumlar için kayıtlı zaman tercih edilmeli.
- Model basittir (lojistik regresyon). Poisson/Dixon-Coles, lig ayrımı, dinlenme ve motivasyon özellikleri sıradaki işlerdir.
- Kilitli set defteri tarayıcıda `localStorage`'da tutulur; tarayıcı verisi silinirse koruma kaybolur. Ekip kullanımında defter depoya (`lockbox_registry.json`) işlenmelidir.
