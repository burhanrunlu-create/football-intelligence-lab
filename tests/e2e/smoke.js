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
  p.on("response", (r) => { if (r.status() >= 400 && !r.url().includes("/prospective-log/")) errs.push(`${r.status()} ${r.url()}`); });
  p.on("console", (m) => { if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) errs.push(m.text()); });
  await p.goto(URL);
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
  if (!/v6/.test(pred) || !/v1/.test(pred)) fail("Lig bazında sürüm seçimi görünmüyor: " + pred.slice(0, 300));
  if (errs.length) fail("Konsol hataları: " + errs.join(" | "));
  console.log("Tarayıcı duman testi geçti.");
  await b.close();
})().catch((e) => fail(e.message));
