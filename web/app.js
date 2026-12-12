// Python kodu (futbol_lab) tarayıcıda Pyodide ile çalışır. Kurulum gerekmez.
const params = new URLSearchParams(location.search);
const PYODIDE_BASE = params.get("pyodide") || "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/";
const MODULES = ["__init__", "schema", "validation", "gate", "features", "dynamics", "inplay", "similarity", "forward_eval", "model", "evaluation",
                 "anomaly", "synthetic", "pipeline", "poisson", "versions", "web_api", "sources/__init__", "sources/football_data"];
const REG_KEY = "futbol_lab_lockbox_registry";
const $ = (id) => document.getElementById(id);
let py = null, csvText = null;

function esc(v) { return String(v ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function pct(x, d = 1) { return x == null ? "–" : (100 * x).toFixed(d) + "%"; }
function setStatus(t) { $("status").textContent = t; }
function busy(b) { ["runCheck", "runExp", "demo"].forEach((id) => ($(id).disabled = b || (id !== "demo" && !csvText) || !py)); }
function showRegistry() { $("registry").textContent = localStorage.getItem(REG_KEY) || "{}"; }

function table(rows, cols) {
  if (!rows || !rows.length) return "<p class='sub'>Kayıt yok.</p>";
  cols = cols || Object.keys(rows[0]);
  return `<div class="scroll"><table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${
    rows.map((r) => `<tr>${cols.map((c) => `<td>${esc(Array.isArray(r[c]) ? r[c].join(", ") : r[c])}</td>`).join("")}</tr>`).join("")
  }</tbody></table></div>`;
}

async function boot() {
  const s = document.createElement("script");
  s.src = PYODIDE_BASE + "pyodide.js";
  await new Promise((ok, fail) => { s.onload = ok; s.onerror = () => fail(new Error("Pyodide yüklenemedi")); document.head.appendChild(s); });
  py = await loadPyodide({ indexURL: PYODIDE_BASE });
  setStatus("numpy ve pandas yükleniyor…");
  await py.loadPackage(["numpy", "pandas"]);
  py.FS.mkdirTree("/home/pyodide/futbol_lab/sources");
  for (const m of MODULES) {
    const r = await fetch(`futbol_lab/${m}.py`);
    if (!r.ok) throw new Error(`futbol_lab/${m}.py bulunamadı`);
    py.FS.writeFile(`/home/pyodide/futbol_lab/${m}.py`, await r.text());
  }
  py.runPython("import sys; sys.path.insert(0, '/home/pyodide'); from futbol_lab import web_api");
  setStatus("Hazır.");
  busy(false);
  showRegistry();
}

function setData(text, name) {
  csvText = text;
  const lines = text.trim().split(/\r?\n/).length - 1;
  $("dataInfo").textContent = `${name}: ${lines} satır yüklendi.`;
  busy(false);
}

$("file").addEventListener("change", async (e) => {
  const files = [...e.target.files];
  if (!files.length) return;
  busy(true); setStatus("Dosyalar dönüştürülüyor…");
  try {
    const texts = await Promise.all(files.map((f) => f.text()));
    py.globals.set("_texts", JSON.stringify(texts));
    const csv = py.runPython("web_api.prepare_input(_texts)");
    setData(csv, files.length === 1 ? files[0].name : `${files.length} dosya`);
    $("asof").value = "";
    setStatus("Hazır.");
  } catch (err) { setStatus("Dosya okunamadı: " + err.message); console.error(err); busy(false); }
});

$("demo").addEventListener("click", () => {
  const t = py.runPython("web_api.demo_csv()");
  setData(t, "Sentetik örnek (gerçek maç değildir)");
  $("asof").value = "2025-03-28T00:00"; // son haftanın maçları henüz oynanmamış sayılır
});

$("runCheck").addEventListener("click", async () => {
  busy(true); setStatus("Denetleniyor…");
  try {
    py.globals.set("_csv", csvText);
    py.globals.set("_asof", $("asof").value.trim());
    py.globals.set("_min", Number($("minscore").value || 50));
    const out = JSON.parse(py.runPython("web_api.run_check(_csv, _asof, _min)"));
    renderCheck(out);
    setStatus("Tamamlandı.");
  } catch (err) { setStatus("Hata: " + err.message); console.error(err); }
  busy(false);
});

$("runExp").addEventListener("click", async () => {
  busy(true); setStatus("Deneyler çalışıyor (birkaç saniye sürebilir)…");
  await new Promise((r) => setTimeout(r, 30));
  try {
    py.globals.set("_csv", csvText);
    // Depodaki ortak defter (açılmış ve mühürlü setler) + bu tarayıcının defteri
    let shared = {};
    try { const r = await fetch("lockbox_registry.json"); if (r.ok) shared = await r.json(); } catch (_) {}
    const merged = { ...shared, ...JSON.parse(localStorage.getItem(REG_KEY) || "{}") };
    py.globals.set("_reg", JSON.stringify(merged));
    const out = JSON.parse(py.runPython("web_api.run_experiments(_csv, _reg)"));
    localStorage.setItem(REG_KEY, JSON.stringify(out["defter"], null, 1));
    showRegistry();
    renderExp(out);
    setStatus("Tamamlandı.");
  } catch (err) { setStatus("Hata: " + err.message); console.error(err); }
  busy(false);
});

$("clearReg").addEventListener("click", () => {
  if (confirm("Kilitli set defteri silinsin mi? Daha önce kullanılmış setler yeniden kullanılabilir hale gelir.")) {
    localStorage.removeItem(REG_KEY); showRegistry();
  }
});

function renderCheck(o) {
  const g = o["kapı"], a = o["analiz_edilebilirlik"], v = o["doğrulama"];
  const comps = Object.entries(a["bileşenler"]).map(([k, x]) => `<div class="stat"><div class="k">${esc(k.replaceAll("_", " "))}</div><div>${pct(x, 0)}</div></div>`).join("");
  $("gateCard").hidden = false;
  $("gateCard").innerHTML = `<h2>2. Tahmin kapısı</h2>
    <div class="grid">
      <div class="stat"><div class="k">Karar</div><div class="big ${g["tahmin_izni"] ? "ok" : "bad"}">${g["tahmin_izni"] ? "Tahmin üretilebilir" : "Tahmin engellendi"}</div></div>
      <div class="stat"><div class="k">Analiz edilebilirlik puanı</div><div class="big">${a["puan"]}</div><div class="k">Kritik hata varsa puan ne olursa olsun tahmin üretilmez.</div></div>
      <div class="stat"><div class="k">Kritik hata / uyarı</div><div class="big"><span class="bad">${v["kritik_hata_sayısı"]}</span> / <span class="warn">${v["uyarı_sayısı"]}</span></div></div>
    </div>
    ${g["gerekçeler"].length ? `<p><b>Gerekçeler:</b></p><ul>${g["gerekçeler"].map((r) => `<li class="bad">${esc(r)}</li>`).join("")}</ul>` : ""}
    <p class="sub" style="margin-top:12px">Puan bileşenleri</p><div class="grid">${comps}</div>`;
  $("issuesCard").hidden = false;
  $("issuesCard").innerHTML = `<h2>3. Veri denetimi</h2>` + table(v["sorunlar"], ["kod", "önem", "açıklama", "etkilenen_satır", "örnek_maçlar"]);
  $("predCard").hidden = false;
  $("predCard").innerHTML = `<h2>4. Tahminler</h2>` + (o["tahminler"] === null
    ? `<p class="bad">Kritik veri hatası veya yetersiz puan nedeniyle tahmin üretilmedi.</p>`
    : !o["tahminler"].length ? `<p class="sub">Skoru olmayan (oynanmamış) maç yok. Yaklaşan maçlar için football-data.co.uk <code>fixtures.csv</code> dosyasını da yükleyin.</p>`
    : table(o["tahminler"], ["league", "kickoff", "home_team", "away_team", "Ev sahibi kazanır", "Beraberlik", "Deplasman kazanır", "model", "history_home", "history_away", "odds_timing"])
      + `<p class="sub">model: o lig için kilitli set değerlendirmesiyle yürürlüğe alınmış sürüm (Süper Lig v1; beş büyük lig v6). Sınanmamış liglerde varsayılan v1 kullanılır. history_*: takımın son form penceresindeki maç sayısı (en çok 5). odds_timing: oranların kayıt zamanı durumu.</p>`);
}

function verdictClass(v) { return v.startsWith("DAHA") || v.startsWith("KÖTÜLEŞME YOK") ? "ok" : v.startsWith("BELİRSİZ") || v.startsWith("KÜÇÜK") ? "warn" : "bad"; }

function renderExp(o) {
  $("expCard").hidden = false;
  if (o["sürüm_deneyi_hatası"]) {
    $("expCard").innerHTML = `<h2>5. Sürüm karşılaştırması</h2><p class="bad">${esc(o["sürüm_deneyi_hatası"])}</p>
      <p class="sub">Bu beklenen bir korumadır: aynı kilitli test seti ikinci kez açılamaz. Yeni bir sürümü değerlendirmek için daha önce kullanılmamış maçlar (ör. yeni sezon) ekleyin.</p>`;
  } else {
    const e = o["sürüm_deneyi"];
    const rows = [["v1 (güç farkı) vs sıklık tabanı", e["v1_vs_taban"]], ["v2 (güç + form) vs v1", e["v2_vs_v1"]]].flatMap(([n, r]) =>
      ["rps", "log_loss"].map((m) => ({ "karşılaştırma": n, "kilitli set": `${r["kilitli_set"]} (${r["maç_sayısı"]} maç)`, "ölçü": r[m].metric,
        "eski": r[m].mean_old, "yeni": r[m].mean_new, "fark (yeni−eski)": r[m].diff, "%90 aralık": `[${r[m].ci_low}, ${r[m].ci_high}]`,
        "tolerans payı": r[m].margin, "karar": r[m].verdict, "açıklama": r[m].explanation })));
    $("expCard").innerHTML = `<h2>5. Sürüm karşılaştırması</h2>
      <p class="sub">Eğitim: ${esc(e["eğitim_sezonları"].join(", "))} · Kilitli set A: ${esc(e["kilitli_set_A"])} · Kilitli set B: ${esc(e["kilitli_set_B"])}. Düşük değer daha iyidir.</p>
      ${table(rows)}<p class="sub">Aynı kilitli seti ikinci sürüm için kullanma denemesi: <b>${esc(e["tekrar_kullanım_engeli"])}</b></p>`;
    $("expCard").querySelectorAll("td:nth-child(9)").forEach((td) => td.classList.add(verdictClass(td.textContent)));
  }
  const a = o["anomali_deneyi"], h = a["bağımsız_değerlendirme_yarısı"], t = a["ayarlama_yarısı"];
  const over = h["yanlış_alarm_oranı"] > a["yanlış_alarm_bütçesi"];
  $("anomCard").hidden = false;
  $("anomCard").innerHTML = `<h2>6. Anomali tespiti: yakalama ve yanlış alarm</h2>
    <p class="sub">${a["satır"]} satıra ${a["eklenen_hata"]} bilinen hata eklendi. Eşik ilk yarıda, yanlış alarm oranı ≤ ${pct(a["yanlış_alarm_bütçesi"])} olacak şekilde seçildi (${a["seçilen_eşik"]}); sonuçlar eşiğin görmediği ikinci yarıdan.</p>
    <div class="grid">
      <div class="stat"><div class="k">Yakalama oranı</div><div class="big">${pct(h["yakalama_oranı"])}</div><div class="k">${h["hatalı_satır"] - h["kaçırılan_hata"]}/${h["hatalı_satır"]} hata</div></div>
      <div class="stat"><div class="k">Yanlış alarm oranı</div><div class="big ${over ? "bad" : "ok"}">${pct(h["yanlış_alarm_oranı"], 2)}</div><div class="k">${h["yanlış_alarm_sayısı"]}/${h["temiz_satır"]} temiz satır${over ? " · bütçe aşıldı" : ""}</div></div>
      <div class="stat"><div class="k">Kesinlik</div><div class="big">${pct(h["kesinlik"])}</div><div class="k">Alarmların gerçekten hata olma oranı</div></div>
      <div class="stat"><div class="k">Ayarlama yarısında</div><div>yakalama ${pct(t["yakalama_oranı"])} · yanlış alarm ${pct(t["yanlış_alarm_oranı"], 2)}</div></div>
    </div>
    <p class="sub" style="margin-top:12px">Hata türüne göre yakalama (bağımsız yarı): ${Object.entries(h["türe_göre_yakalama"]).map(([k, x]) => `${esc(k.replaceAll("_", " "))} ${pct(x, 0)}`).join(" · ")}</p>
    <details><summary>Eşik tablosu (bağımsız yarı)</summary>${table(a["eşik_tablosu_bağımsız_yarı"], ["eşik", "yakalama_oranı", "yanlış_alarm_oranı", "kesinlik", "yanlış_alarm_sayısı", "kaçırılan_hata"])}</details>`;
}

function logBase() {
  if (params.get("log")) return params.get("log");
  const m = location.hostname.match(/^([^.]+)\.github\.io$/);
  const repo = location.pathname.split("/").filter(Boolean)[0];
  return m && repo ? `https://raw.githubusercontent.com/${m[1]}/${repo}/prospective-log/` : null;
}

function parseCsv(text) {
  const rows = []; let row = [], cur = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"' && text[i + 1] === '"') { cur += '"'; i++; } else if (c === '"') q = false; else cur += c; }
    else if (c === '"') q = true; else if (c === ",") { row.push(cur); cur = ""; }
    else if (c === "\n") { row.push(cur); rows.push(row); row = []; cur = ""; } else if (c !== "\r") cur += c;
  }
  if (cur || row.length) { row.push(cur); rows.push(row); }
  const [h, ...rest] = rows; return rest.filter((r) => r.length === h.length).map((r) => Object.fromEntries(h.map((k, i) => [k, r[i]])));
}

async function loadForward() {
  const base = logBase();
  if (!base) { $("fwdBody").textContent = "Günlük yalnızca GitHub Pages üzerinde (veya ?log=<adres> ile) gösterilir."; return; }
  try {
    let all = null;
    const ar = await fetch(base + "summary_all.json", { cache: "no-store" });
    if (ar.ok) all = await ar.json();
    else {
      const sr = await fetch(base + "summary_t1.json", { cache: "no-store" });
      if (!sr.ok) { $("fwdBody").textContent = "Günlük henüz oluşturulmadı (ilk otomatik çalıştırma bekleniyor)."; return; }
      all = { T1: await sr.json() };
    }
    const rows = Object.entries(all).map(([div, s]) => {
      const last = s["son_çalıştırma"] || {};
      return { "lig": s["lig"] || div, "sürüm": s["yürürlükteki_sürüm"] || "", "sürüm durumu": s["sürüm_durumu"] || "", "son çalıştırma": (last.run_at || "").slice(0, 16).replace("T", " "),
        "durum": s["hata"] ? "hata: " + s["hata"] : (last.status || "") + (last.reasons ? " · " + last.reasons : ""),
        "kayıtlı tahmin": s["günlükteki_tahmin"] ?? "", "sonuçlanan": s["sonuçlanan"] ?? "",
        "model RPS": s["model_rps_aynı_maçlar"] ?? s["model_rps"] ?? "", "piyasa RPS (aynı maçlar)": s["piyasa_rps_aynı_maçlar"] ?? "" };
    });
    const preds = [];
    await Promise.all(Object.keys(all).map(async (div) => {
      const r = await fetch(base + `predictions_${div.toLowerCase()}.csv`, { cache: "no-store" });
      if (r.ok) parseCsv(await r.text()).forEach((p) => preds.push({ ...p, lig: all[div]["lig"] || div }));
    }));
    preds.sort((a, b) => (a.kickoff < b.kickoff ? 1 : -1));
    $("fwdBody").innerHTML = table(rows) + (preds.length ? `<p class="sub" style="margin-top:12px">Son 30 kayıt</p>` + table(preds.slice(0, 30),
        ["lig", "kickoff", "home_team", "away_team", "p_home", "p_draw", "p_away", "model", "predicted_at"]) : "<p class='sub'>Henüz yaklaşan maç kaydedilmedi; kaynak fikstürü genellikle cuma ve salı öğleden sonra yayınlar.</p>");
  } catch (e) { $("fwdBody").textContent = "Günlük okunamadı: " + e.message; }
}

loadForward();
boot().catch((e) => setStatus("Başlatılamadı: " + e.message));
