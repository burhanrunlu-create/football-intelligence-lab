// Tarayıcı duman testi: site gerçek Chromium'da açılır, Python (Pyodide) yüklenir,
// sentetik demo ve football-data biçimindeki dosyalarla tahmin üretilir.
// Kullanım: node tests/e2e/smoke.js <site_url>
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const URL = process.argv[2] || "http://localhost:8000/";
const fail = (m) => { console.error("BAŞARISIZ:", m); process.exit(1); };

(async () => {
  const b = await chromium.launch();
  const p = await b.newPage();
  const errs = [];
  p.on("pageerror", (e) => errs.push(e.message));
  // Sitenin kendi dosyalarındaki yükleme hataları başarısızlıktır. İleriye dönük günlük
  // (prospective-log dalı) dış bir kaynaktır; henüz yoksa uygulama bunu zaten gösterir.
  p.on("response", (r) => { if (r.status() >= 400 && !r.url().includes("/prospective-log/") && !r.url().includes("/test-log/")) errs.push(`${r.status()} ${r.url()}`); });
  p.on("console", (m) => { if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) errs.push(m.text()); });
  // 1) Hazır sonuç ekranları (test günlüğü: tests/e2e/log_fixture → _site/test-log/)
  await p.goto(URL + "?log=test-log/");
  await p.waitForFunction(() => document.querySelectorAll("#homeTop .sel").length > 0 || /henüz|bulunamadı/.test(document.getElementById("homeTop").textContent), null, { timeout: 30000 });
  if (!(await p.locator("#homeTop .sel").count())) fail("Ana sayfada seçenek yok: " + (await p.textContent("#homeTop")).slice(0, 200));
  if (!/Son güncelleme/.test(await p.textContent("#homeHead"))) fail("Güncelleme zamanı gösterilmiyor");
  if (!(await p.locator("#homeCoupons .sel").count())) fail("Kupon bölümü boş");
  await p.click("#tabs button[data-view=bulten]");
  await p.waitForFunction(() => document.querySelectorAll("#bList .sel").length > 0, null, { timeout: 15000 }).catch(() => {});
  const nAll = await p.locator("#bList .sel").count();
  if (!nAll) fail("Bülten listesi boş");
  // Tercih listesi: yalnızca gerçek oranı ≥ 1,30 olan seçenekler
  const odds = await p.$$eval("#bList .sel .kv > div:first-child b", (els) => els.map((e) => Number(e.textContent)));
  if (!odds.length || odds.some((o) => !(o >= 1.3))) fail("Tercih listesinde oranı olmayan veya 1,30 altı seçenek var: " + odds.slice(0, 10));
  await p.selectOption("#fOran", "1.8-2.2");
  const odds2 = await p.$$eval("#bList .sel .kv > div:first-child b", (els) => els.map((e) => Number(e.textContent)));
  if (odds2.some((o) => o < 1.8 || o >= 2.2)) fail("Oran filtresi çalışmıyor");
  await p.selectOption("#fOran", "");
  await p.fill("#fMin", "90"); await p.dispatchEvent("#fMin", "input");
  if ((await p.locator("#bList .sel").count()) > nAll) fail("Olasılık filtresi çalışmıyor");
  await p.click("#bSub button[data-b=analiz]");
  if (!(await p.locator("#bAnalyses details.sel").count())) fail("Maç analizleri boş");
  await p.click("#bSub button[data-b=liste]");
  for (const [v, el] of [["kupon", "#cList"], ["canli", "#liveStatus"], ["performans", "#pOut"], ["ayarlar", "#setOut"]]) {
    await p.click(`#tabs button[data-view=${v}]`);
    await p.waitForFunction((sel) => document.querySelector(sel).textContent.length > 40 && !/Yükleniyor/.test(document.querySelector(sel).textContent), el, { timeout: 15000 }).catch(() => {});
    const t = await p.textContent(el);
    if (t.length < 40) fail(`${v} ekranı boş`);
    if (v === "kupon") { await p.waitForFunction(() => /Sanal kasalar/.test(document.querySelector("#cList").textContent), null, { timeout: 10000 }).catch(() => {}); if (!/Sanal kasalar/.test(await p.textContent(el))) fail("Sanal kasa bölümü görünmüyor"); }
    if (v === "performans" && !(/Günlük kör testler/.test(t) && /Sistematik hata taraması/.test(t))) fail("Günlük kör test bölümü görünmüyor");
  }
  // Canlı ekran: test işçi yanıtı (tests/e2e/log_fixture/livefx/live) ile olasılık, veri yaşı ve istatistik gösterilmeli
  await p.goto(URL + "?log=test-log/&live=test-log/livefx/");
  await p.click("#tabs button[data-view=canli]");
  await p.waitForFunction(() => document.querySelectorAll("#liveStatus .sel").length > 0, null, { timeout: 15000 }).catch(() => {});
  const lt = await p.textContent("#liveStatus");
  if (!/63\. dk/.test(lt) || !/Kalan sürede gol/.test(lt)) fail("Canlı maç kartı/olasılıklar gösterilmiyor: " + lt.slice(0, 200));
  if (!/dakika önce alındı/.test(lt)) fail("Canlı veri gecikmesi gösterilmiyor");
  if (!/gerçek xG/.test(lt)) fail("Canlı istatistikler gösterilmiyor");

  // Kuponlar: üç kategori, her maç en fazla bir kuponda
  await p.click("#tabs button[data-view=kupon]");
  const legs = await p.$$eval("#cList .sel ol li b:first-child", (els) => els.map((e) => e.textContent));
  if (new Set(legs).size !== legs.length) fail("Aynı maç birden fazla kuponda");
  // Canlı kaynak duraklatılmışsa açıkça söylenmeli ve canlı olasılık gösterilmemeli
  await p.goto(URL + "?log=test-log/&live=test-log/livepaused/#canli");
  await p.waitForFunction(() => /kapalı/.test(document.getElementById("liveStatus").textContent), null, { timeout: 15000 }).catch(() => {});
  if (!/Canlı veri şu an kapalı/.test(await p.textContent("#liveStatus"))) fail("Duraklatılmış canlı kaynak açıkça belirtilmiyor");
  // Mobil görünüm: yatay taşma olmamalı
  await p.setViewportSize({ width: 390, height: 844 });
  for (const v of ["anasayfa", "bulten", "kupon", "performans"]) {
    await p.goto(URL + `?log=test-log/&live=test-log/livepaused/#${v}`);
    await p.waitForTimeout(1500);
    const over = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (over > 2) fail(`Mobilde yatay taşma (${v}): ${over}px`);
  }
  await p.setViewportSize({ width: 1280, height: 900 });

  if (process.env.SKIP_PYODIDE) {  // yalnızca yerel hızlı deneme; CI her zaman tam testi çalıştırır
    if (errs.length) fail("Sayfa hataları: " + errs.join(" | "));
    console.log("TAMAM (Pyodide bölümü atlandı)"); await b.close(); return;
  }
  // 2) Araştırma Merkezi: Python (Pyodide) yalnızca burada yüklenir
  await p.click("#tabs button[data-view=ayarlar]");
  await p.click("#rcNav button[data-view=analiz]");
  await p.waitForFunction(() => /^(Hazır|Başlatılamadı)/.test(document.getElementById("status").textContent), null, { timeout: 240000 });
  const st = await p.textContent("#status");
  if (!st.startsWith("Hazır")) fail("Python ortamı başlatılamadı: " + st);

  await p.click("#demo");
  await p.click("#runCheck");
  await p.waitForFunction(() => /Tamamlandı|Hata/.test(document.getElementById("status").textContent), null, { timeout: 120000 });
  const demoRows = await p.locator("#predCard tbody tr").count();
  if (demoRows !== 9) fail(`Demo 9 tahmin üretmeli, ${demoRows} üretti: ` + (await p.textContent("#status")));

  const fx = path.join(__dirname, "fixtures");
  const files = fs.readdirSync(fx).map((f) => ({ name: f, mimeType: "text/csv", buffer: fs.readFileSync(path.join(fx, f)) }));
  await p.setInputFiles("#file", files);
  await p.waitForFunction(() => /satır yüklendi|okunamadı/.test(document.getElementById("dataInfo").textContent + document.getElementById("status").textContent), null, { timeout: 60000 });
  await p.fill("#asof", "2026-12-11T00:00");
  await p.click("#runCheck");
  await p.waitForFunction(() => /Tamamlandı|Hata/.test(document.getElementById("status").textContent) && !document.getElementById("runCheck").disabled, null, { timeout: 120000 });
  const pred = await p.textContent("#predCard");
  if (!/v8/.test(pred) || !/v1/.test(pred)) fail("Lig bazında sürüm seçimi görünmüyor: " + pred.slice(0, 300));

  // Maç analizi ekranı
  await p.click("#rcNav button[data-view=mac]");
  if (!(await p.locator("#matchSel option").count())) fail("Maç listesi boş");
  await p.click("#runMatch");
  await p.waitForFunction(() => /Maç öncesi özellikler|Hata|engellendi/.test(document.getElementById("matchOut").textContent), null, { timeout: 180000 });
  const mo = await p.textContent("#matchOut");
  if (!/1X2 dışı sonuç dağılımları/.test(mo)) fail("1X2 dışı dağılımlar gösterilmedi");
  if (!/Maç öncesi özellikler/.test(mo) || !/v8/.test(mo)) fail("Maç analizi üretilmedi: " + mo.slice(0, 300));
  await p.click("#runLive");
  await p.waitForFunction(() => /Kaynak:|Hata/.test(document.getElementById("liveOut").textContent), null, { timeout: 60000 });
  const lo = await p.textContent("#liveOut");
  if (!/nihai sonuç/i.test(lo) || !/Benzer tarihsel durumlar/.test(lo)) fail("Canlı hesaplayıcı / benzer durumlar çalışmadı: " + lo.slice(0, 200));

  // Bilgi ekranları
  for (const [view, el, minRows] of [["modeller", "#modelOut", 5], ["kor", "#lockOut", 4], ["kapsam", "#covOut", 20], ["hipotez", "#hypOut", 20], ["arastirma", "#resOut", 30], ["durum", "#statusOut", 5]]) {
    await p.click(`#rcNav button[data-view=${view}]`);
    await p.waitForFunction((sel) => document.querySelectorAll(sel + " tbody tr").length > 0, el, { timeout: 30000 }).catch(() => {});
    const n = await p.locator(el + " tbody tr").count();
    if (n < minRows) fail(`${view} ekranı boş (${n} satır)`);
  }
  if (errs.length) fail("Konsol hataları: " + errs.join(" | "));
  console.log("Tarayıcı duman testi geçti.");
  await b.close();
})().catch((e) => fail(e.message));
