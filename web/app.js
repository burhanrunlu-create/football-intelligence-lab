// Python kodu (futbol_lab) tarayıcıda Pyodide ile çalışır. Kurulum gerekmez.
const params = new URLSearchParams(location.search);
const PYODIDE_BASE = params.get("pyodide") || "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/";
const MODULES = ["__init__", "schema", "validation", "gate", "features", "dynamics", "inplay", "similarity", "results_feed", "postmortem", "forward_eval", "scenario", "markets", "bulletin", "model", "evaluation",
                 "anomaly", "synthetic", "pipeline", "poisson", "versions", "web_api", "sources/__init__", "sources/football_data", "sources/wikipedia_results", "sources/football_data_org", "sources/odds_api"];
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
  $("runLive").disabled = false;
  fillMatches();
}

function setData(text, name) {
  csvText = text;
  const lines = text.trim().split(/\r?\n/).length - 1;
  $("dataInfo").textContent = `${name}: ${lines} satır yüklendi.`;
  busy(false);
  fillMatches();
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
        "RPS": s["rps"] ?? s["model_rps"] ?? "", "Brier": s["brier"] ?? "", "log-loss": s["log_loss"] ?? "", "1X2 isabet": s["isabet_1x2"] ?? "",
        "piyasa RPS (aynı maçlar)": s["piyasa_rps_aynı_maçlar"] ?? "",
        "kaçırılan (fikstürde yoktu)": s["kaçırılan_maçlar"] ? `${s["kaçırılan_maçlar"]["kaçırılan"]} / ${s["kaçırılan_maçlar"]["başlangıçtan_sonra_oynanan"]}` : "" };
    });
    const preds = [];
    await Promise.all(Object.keys(all).map(async (div) => {
      const r = await fetch(base + `predictions_${div.toLowerCase()}.csv`, { cache: "no-store" });
      if (r.ok) parseCsv(await r.text()).forEach((p) => preds.push({ ...p, lig: all[div]["lig"] || div }));
    }));
    preds.sort((a, b) => (a.kickoff < b.kickoff ? 1 : -1));
    let evalHtml = "";
    try {
      const er = await fetch(base + "evaluation_all.json", { cache: "no-store" });
      if (er.ok) {
        const ev = await er.json();
        evalHtml = `<h3 style="font-size:15px">Tüm ligler birlikte</h3><p class="sub">Sonuçlanan: ${ev["sonuçlanan"] ?? 0} / ${ev["günlükteki_tahmin"] ?? 0} tahmin.`
          + (ev.rps != null ? ` RPS ${ev.rps} · Brier ${ev.brier} · log-loss ${ev.log_loss} · 1X2 isabet ${pct(ev.isabet_1x2)}` : " Henüz puanlanacak sonuç yok.") + "</p>";
        if (ev["kalibrasyon"]) evalHtml += "<p class='sub'>Kalibrasyon (tahmin edilen olasılık ↔ gerçekleşme sıklığı)</p>" + table(ev["kalibrasyon"]);
        for (const [k, v] of Object.entries(ev["kırılımlar"] || {})) {
          evalHtml += `<p class="sub">Kırılım: ${esc(k)}</p>` + table(Object.entries(v).map(([g, m]) => ({ grup: g, ...m })));
        }
        if (ev["başarısızlık_türleri"]) evalHtml += "<p class='sub'>Başarısızlık türleri: " + Object.entries(ev["başarısızlık_türleri"]).map(([k, v]) => `${esc(k)}: ${v}`).join(" · ") + "</p>";
      }
    } catch (_) {}
    $("fwdBody").innerHTML = table(rows) + evalHtml + (preds.length ? `<p class="sub" style="margin-top:12px">Son 30 kayıt</p>` + table(preds.slice(0, 30),
        ["lig", "kickoff", "home_team", "away_team", "p_home", "p_draw", "p_away", "model", "model_status", "predicted_at", "data_sha256", "code_commit"]) : "<p class='sub'>Henüz yaklaşan maç kaydedilmedi; kaynak fikstürü genellikle cuma ve salı öğleden sonra yayınlar.</p>");
  } catch (e) { $("fwdBody").textContent = "Günlük okunamadı: " + e.message; }
}

// ---- Ekranlar ----
const loaded = {};
async function getJSON(path) {
  const r = await fetch(path, { cache: "no-store" });
  if (!r.ok) throw new Error(path + " bulunamadı");
  return r.json();
}
function ciText(x) { return x ? `${x["fark"] >= 0 ? "+" : ""}${x["fark"]} [${x["aralık"][0]}; ${x["aralık"][1]}]` : "–"; }
function ciClass(x) { return !x ? "" : x["aralık"][1] < 0 ? "ok" : x["aralık"][0] > 0 ? "bad" : "warn"; }

const MAIN_VIEWS = ["anasayfa", "bulten", "kupon", "canli", "performans", "ayarlar"];
const RC_VIEWS = ["analiz", "mac", "modeller", "kor", "kalite", "kapsam", "hipotez", "arastirma", "durum"];
let booting = null;
function showView(v) {
  if (![...MAIN_VIEWS, ...RC_VIEWS].includes(v)) v = "anasayfa";
  document.querySelectorAll(".view").forEach((el) => (el.hidden = el.id !== "view-" + v));
  const rc = RC_VIEWS.includes(v);
  $("rcNav").hidden = !(rc || v === "ayarlar");
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.view === v || (rc && b.dataset.view === "ayarlar")));
  document.querySelectorAll("#rcNav button").forEach((b) => b.classList.toggle("on", b.dataset.view === v));
  if ((v === "analiz" || v === "mac") && !booting) booting = boot().catch((e) => setStatus("Başlatılamadı: " + e.message));
  if (loaded[v]) return;
  loaded[v] = true;
  const r = { anasayfa: renderHome, bulten: renderBulletin, kupon: renderCoupons, canli: renderLive, performans: renderPerformance, ayarlar: renderSettings,
    arastirma: renderResearch, kor: renderLockboxes, modeller: renderModels, kapsam: renderCoverage, hipotez: renderHypotheses, kalite: renderQuality, durum: renderStatus }[v];
  if (r) r().catch((e) => { loaded[v] = false; console.warn(e); });
  if (v === "kor") loadForward();
}
document.querySelectorAll("#tabs button, #rcNav button").forEach((b) => b.addEventListener("click", () => { showView(b.dataset.view); history.replaceState(null, "", "#" + b.dataset.view); }));

async function renderModels() {
  const d = await getJSON("results/model_diagnostics.json");
  const m = Object.entries(d["modeller"]).map(([k, v]) => ({ model: k, RPS: v.rps, Brier: v.brier, "log-loss": v.log_loss, "1X2 isabet": pct(v.isabet_1x2), ECE: v.ece }));
  let h = `<p class="sub">${d["maç"]} maç, test sezonları ${d["test_sezonları"].join(", ")} (her sezon yalnızca önceki sezonlarla kurulan modellerle). Mühürlü veri dışlandı.</p>` + table(m);
  h += `<p class="sub">Piyasa referansı (oran kayıt zamanı bilinmiyor; girdi değil): RPS ${d["piyasa_referansı"]["rps"]}, aynı maçlarda v6 ${d["piyasa_referansı"]["v6_aynı_maçlar"]}.</p>`;
  h += "<h3 style='font-size:15px'>Farklar (negatif = daha iyi, %90 aralık)</h3>" + table(Object.entries(d["karşılaştırmalar"]).filter(([, v]) => v["fark"] !== undefined)
    .map(([k, v]) => ({ karşılaştırma: k.replaceAll("_", " "), fark: ciText(v) })));
  h += "<h3 style='font-size:15px'>v8 adayı − v6, sezon ve lig bazında</h3>" + table([...Object.entries(d["karşılaştırmalar"]["v8_aday_eksi_v6_sezon"]), ...Object.entries(d["karşılaştırmalar"]["v8_aday_eksi_v6_lig"])].map(([k, v]) => ({ kırılım: k, fark: ciText(v) })));
  h += "<h3 style='font-size:15px'>Modeller arası görüş ayrılığı (v1 ↔ v5)</h3>" + table(d["görüş_ayrılığı"]);
  h += "<h3 style='font-size:15px'>Belirsizlik (v6 entropisi)</h3>" + table(d["belirsizlik"]);
  const cal = d["modeller"]["v8_aday"]["kalibrasyon"];
  h += "<h3 style='font-size:15px'>Kalibrasyon (v8 adayı): [tahmin, gerçekleşme, maç]</h3>" + table(Object.entries(cal).map(([k, rows]) => ({ sonuç: k, dilimler: rows.map((r) => `${r[0]}→${r[1]}`).join("  ") })));
  const g = d["ligler_arası"][Object.keys(d["ligler_arası"])[0]];
  h += "<h3 style='font-size:15px'>Ligler arası genellenebilirlik (satır: eğitim ligi, sütun: test ligi, RPS)</h3>" + table(Object.entries(g).map(([src, row]) => ({ "eğitim ↓ / test →": src, ...row })));
  h += "<h3 style='font-size:15px'>Otomatik hata sınıflandırma</h3><p class='sub'>Oranlar: " + Object.entries(d["hata_sınıflandırma"]["oranlar"]).map(([k, v]) => `${esc(k)} ${pct(v)}`).join(" · ") + "</p>"
    + table(d["hata_sınıflandırma"]["yoğunlaşmalar"].slice(0, 20));
  $("modelOut").innerHTML = h;
}

async function renderLockboxes() {
  const reg = await getJSON("lockbox_registry.json");
  const files = { "A": "lockbox_t1_A.json", "B": "lockbox_t1_B.json", "D": "lockbox_multi_D.json", "E": "lockbox_multi_E.json" };
  const res = {};
  for (const [k, f] of Object.entries(files)) { try { res[k] = await getJSON("results/" + f); } catch (_) {} }
  const rows = Object.entries(reg).map(([id, e]) => {
    const key = (e.purpose.match(/kilitli set ([A-F])/) || [])[1];
    const r = res[key];
    return { set: key || id, amaç: e.purpose, durum: e.status || "açıldı", maç: e.match_ids.length, açılış: (e.opened_at || "").slice(0, 16),
      karar: r ? `${r.yeni} − ${r.eski}: ${r.rps.diff >= 0 ? "+" : ""}${r.rps.diff} [${r.rps.ci_low}; ${r.rps.ci_high}] → ${r.rps.verdict}` : (e.status === "mühürlü" ? "henüz açılmadı" : "") };
  });
  $("lockOut").innerHTML = "<p class='sub'>Her set yalnızca bir karşılaştırma için, önceden yazılıp GitHub'a gönderilmiş bir ön kayıttan sonra bir kez açılır.</p>" + table(rows);
}

async function renderCoverage() {
  const c = await getJSON("results/coverage.json");
  const rows = c["football_data"].map((r) => ({ lig: r.lig, sezon: r.sezon, oynanan: r.oynanan, hükmen: r.hükmen, "oran": pct(r.oran_kapsamı, 0),
    "isabetli şut": pct(r.isabetli_şut_kapsamı, 0), "devre skoru": pct(r.devre_skoru_kapsamı, 0), rol: r.rol }));
  $("covOut").innerHTML = `<p class="sub">football-data.co.uk (lig maçları). Rol: geliştirme = araştırmada kullanılabilir; mühürlü = hiçbir araştırma adımına giremez.</p>` + table(rows)
    + `<h3 style="font-size:15px">StatsBomb açık verisi</h3><p class="sub">${esc(c.statsbomb.kapsam)} · ${c.statsbomb.maç} maç · ${esc(c.statsbomb.içerik)} · ${esc(c.statsbomb.rol)}</p>`
    + `<h3 style="font-size:15px">Eksik veri</h3><ul>${c["eksik_veri"].map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
}

async function renderHypotheses() {
  const h = await getJSON("results/hypotheses.json");
  $("hypOut").innerHTML = table(h, ["no", "alan", "hipotez", "veri", "sonuç", "durum"]);
}

async function renderQuality() {
  let h = "";
  try {
    const a = await getJSON("results/anomaly_t1.json");
    const ind = { "seçilen eşik": a["seçilen_eşik"], "yanlış alarm bütçesi": a["yanlış_alarm_bütçesi"], "bağımsız yarı": a["bağımsız_değerlendirme_yarısı"], "not": a["not"] };
    h += "<h3 style='font-size:15px'>Anomali dedektörü (Süper Lig geliştirme sezonları, bağımsız yarı)</h3><pre style='white-space:pre-wrap;font-size:12px'>" + esc(JSON.stringify(ind, null, 1)).slice(0, 2500) + "</pre>";
  } catch (_) {}
  h += "<p class='sub'>Kendi verinizin doğrulama raporu (kritik hatalar, uyarılar, analiz edilebilirlik puanı) \"Veri ve tahmin\" ekranında üretilir. Kritik hata, puandan bağımsız olarak tahmini durdurur.</p>";
  const base = logBase();
  if (base) {
    try {
      const all = await (await fetch(base + "summary_all.json", { cache: "no-store" })).json();
      h += "<h3 style='font-size:15px'>Günlük çalıştırmalarının veri durumu</h3>" + table(Object.entries(all).map(([div, s]) => ({ lig: s.lig || div,
        durum: s.hata ? "hata" : (s["son_çalıştırma"] || {}).status, gerekçe: s.hata || (s["son_çalıştırma"] || {}).reasons || "", "veri özeti": (s["son_çalıştırma"] || {}).data_sha256 || "" })));
    } catch (_) {}
  }
  $("qualOut").innerHTML = h;
}

function md(text) {
  const lines = text.split("\n"); let out = "", i = 0;
  const inline = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`(.+?)`/g, "<code>$1</code>");
  while (i < lines.length) {
    const l = lines[i];
    if (l.startsWith("|")) {
      const rows = [];
      while (i < lines.length && lines[i].startsWith("|")) { rows.push(lines[i]); i++; }
      const cells = (r) => r.split("|").slice(1, -1).map((c) => c.trim());
      out += "<div class='scroll'><table><thead><tr>" + cells(rows[0]).map((c) => `<th>${inline(c)}</th>`).join("") + "</tr></thead><tbody>"
        + rows.slice(2).map((r) => "<tr>" + cells(r).map((c) => `<td>${inline(c)}</td>`).join("") + "</tr>").join("") + "</tbody></table></div>";
      continue;
    }
    if (l.startsWith("# ")) out += `<h1>${inline(l.slice(2))}</h1>`;
    else if (l.startsWith("## ")) out += `<h2>${inline(l.slice(3))}</h2>`;
    else if (l.startsWith("### ")) out += `<h3>${inline(l.slice(4))}</h3>`;
    else if (/^(\d+\.|-) /.test(l)) out += `<div>• ${inline(l.replace(/^(\d+\.|-) /, ""))}</div>`;
    else if (l.trim()) out += `<p>${inline(l)}</p>`;
    i++;
  }
  return out;
}
async function renderStatus() {
  const r = await fetch("STATUS.md", { cache: "no-store" });
  $("statusOut").innerHTML = r.ok ? md(await r.text()) : "STATUS.md bulunamadı.";
  showRegistry();
}

// ---- Maç analizi ----
let liveMult = null, lastLambda = null;
function fillMatches() {
  if (!py || !csvText) return;
  try {
    py.globals.set("_csv", csvText);
    const ups = JSON.parse(py.runPython("web_api.upcoming_matches(_csv)"));
    $("matchSel").innerHTML = ups.length ? ups.map((u) => `<option value="${esc(u.match_id)}">${esc(u.label)}</option>`).join("") : "<option value=''>Oynanmamış maç yok</option>";
    $("runMatch").disabled = !ups.length;
  } catch (e) { console.warn(e); }
}
function probRow(name, p) { return p.hata ? { sürüm: name, hata: p.hata } : { sürüm: name, ev: pct(p.ev), beraberlik: pct(p.beraberlik), deplasman: pct(p.deplasman), tanım: p.tanım }; }
$("runMatch").addEventListener("click", async () => {
  const id = $("matchSel").value; if (!id) return;
  $("runMatch").disabled = true; $("matchOut").innerHTML = "<p class='sub'>Hesaplanıyor… (büyük veride 10–30 sn)</p>";
  await new Promise((r) => setTimeout(r, 30));
  try {
    py.globals.set("_csv", csvText); py.globals.set("_mid", id);
    const o = JSON.parse(py.runPython("web_api.analyze_match(_csv, _mid)"));
    if (o.engellendi) { $("matchOut").innerHTML = "<p class='bad'>Kritik veri hatası nedeniyle analiz yapılmadı: " + esc(o.engellendi.reasons.join(" | ")) + "</p>"; return; }
    if (o.hata) { $("matchOut").innerHTML = "<p class='bad'>" + esc(o.hata) + "</p>"; return; }
    let h = `<p><b>${esc(o.maç.ev)} – ${esc(o.maç.deplasman)}</b> · ${esc(o.maç.lig)} · ${esc(o.maç.başlama)}<br><span class="sub">Bu ligde yürürlükteki sürüm: <b>${esc(o.yürürlükteki_sürüm)}</b> (${esc(o.sürüm_durumu)})</span></p>`;
    h += table(Object.entries(o.sürümler).map(([k, v]) => probRow(k, v)));
    if (o.görüş_ayrılığı != null) h += `<p class="sub">Görüş ayrılığı (v1 ↔ v5, toplam değişim uzaklığı): <b>${o.görüş_ayrılığı}</b>. Geliştirme verisinde ayrılığın en yüksek olduğu %20'lik dilimde hata belirgin biçimde daha yüksekti.</p>`;
    if (o.özellikler) h += "<h3 style='font-size:15px'>Maç öncesi özellikler</h3><p class='sub'>" + esc(o.özellik_notu) + "</p>" + table(o.özellikler);
    if (o.benzer_maçlar) {
      const d = o.benzer_maçlar["dağılım(100 maç)"];
      h += `<h3 style="font-size:15px">Benzer geçmiş maçlar</h3><p class="sub">En benzer 100 maçta: ev ${pct(d.ev)} · beraberlik ${pct(d.beraberlik)} · deplasman ${pct(d.deplasman)}. ${esc(o.benzer_maçlar.not)}</p>` + table(o.benzer_maçlar.en_yakın);
    }
    if (o.sonuç_dağılımları) {
      const m = o.sonuç_dağılımları, t3 = (a) => `ev ${pct(a[0])} · X ${pct(a[1])} · dep ${pct(a[2])}`;
      h += `<h3 style="font-size:15px">1X2 dışı sonuç dağılımları</h3><p class="sub">${esc(m.kaynak)}. Tüm değerler tek bir skor dağılımından türetildi; tutarlılık hatası ${m["tutarlılık_hatası_maks"].toExponential(1)}. ${esc(m.not)}</p>`;
      h += table([{ hedef: "İlk yarı", olasılık: t3(m["ilk_yarı_1X2"]) }, { hedef: "İkinci yarı", olasılık: t3(m["ikinci_yarı_1X2"]) },
        { hedef: "İlk golü atan", olasılık: `ev ${pct(m["ilk_golü_atan(ev/dep/yok)"][0])} · dep ${pct(m["ilk_golü_atan(ev/dep/yok)"][1])} · gol yok ${pct(m["ilk_golü_atan(ev/dep/yok)"][2])}` },
        { hedef: "Karşılıklı gol", olasılık: pct(m["karşılıklı_gol"]) },
        ...Object.entries(m["toplam_gol_üst"]).map(([k, v]) => ({ hedef: `Toplam gol > ${k}`, olasılık: pct(v) }))]);
      h += table(m["en_olası_skorlar"].map((r) => ({ skor: r.skor, olasılık: pct(r.olasılık) })));
    }
    $("matchOut").innerHTML = h;
    if (o.lambda) { lastLambda = o.lambda; $("lvLh").value = o.lambda.ev; $("lvLa").value = o.lambda.deplasman; }
  } catch (e) { $("matchOut").innerHTML = "<p class='bad'>Hata: " + esc(e.message) + "</p>"; }
  finally { $("runMatch").disabled = false; }
});
$("runLive").addEventListener("click", async () => {
  try {
    if (!liveMult) { const s = await getJSON("results/inplay_study.json"); liveMult = s["canlı_model"]["çarpanlar"]; }
    py.globals.set("_mult", JSON.stringify(liveMult));
    const v = (id) => Number($(id).value);
    const p = JSON.parse(py.runPython(`web_api.live_probabilities(${v("lvLh")}, ${v("lvLa")}, ${v("lvMin")}, ${v("lvGh")}, ${v("lvGa")}, ${v("lvRh")}, ${v("lvRa")}, _mult)`));
    let h = `<p>Canlı model — nihai sonuç olasılığı: ev <b>${pct(p.ev)}</b> · beraberlik <b>${pct(p.beraberlik)}</b> · deplasman <b>${pct(p.deplasman)}</b></p>`;
    if (!liveBank) liveBank = JSON.stringify(await getJSON("results/inplay_bank.json"));
    py.globals.set("_bank", liveBank);
    const s = JSON.parse(py.runPython(`web_api.live_similar(_bank, ${v("lvMin")}, ${v("lvGh")}, ${v("lvGa")}, ${v("lvRh")}, ${v("lvRa")}, ${v("lvXh")}, ${v("lvXa")}, ${v("lvLh")}, ${v("lvLa")})`));
    if (s.dağılım) {
      const a = s["aralık_%90"];
      h += `<p><b>Benzer tarihsel durumlar</b> (${s.n} durum, aynı skor farkı ve kart durumu): ev ${pct(s.dağılım[0])} [${pct(a[0][0], 0)}–${pct(a[0][1], 0)}] · beraberlik ${pct(s.dağılım[1])} [${pct(a[1][0], 0)}–${pct(a[1][1], 0)}] · deplasman ${pct(s.dağılım[2])} [${pct(a[2][0], 0)}–${pct(a[2][1], 0)}]; kalan gol ort. ev ${s["kalan_gol_ev_dep"][0]}, dep ${s["kalan_gol_ev_dep"][1]}.</p>`;
    }
    h += `<p class="sub">${esc(s.uyarı || "")} ${esc(s.not)} Kaynak: ${esc(s.kaynak || "")}.</p>`;
    $("liveOut").innerHTML = h;
  } catch (e) { $("liveOut").innerHTML = "<p class='bad'>Hata: " + esc(e.message) + "</p>"; }
});


let liveBank = null;
function flat(o, pre = "", out = []) {
  if (o == null || typeof o !== "object" || Array.isArray(o)) { out.push({ ölçü: pre, değer: Array.isArray(o) ? JSON.stringify(o) : o }); return out; }
  if ("fark" in o && "aralık" in o) { out.push({ ölçü: pre, değer: ciText(o) + (o.karar ? " · " + o.karar : "") + (o.sonuç ? " · " + o.sonuç : "") }); return out; }
  for (const [k, v] of Object.entries(o)) flat(v, pre ? pre + " › " + k : k, out);
  return out;
}
const STUDIES = [
  ["era_study", "Veri güncelliği: 2015/16 ilişkileri günümüzde geçerli mi?", ["2015/16_beş_lig", "güncel_açık_veri", "canlı_model_aktarımı.dakika", "lig_dönemleri(football-data)"]],
  ["player_study", "Oyuncu zekâsı: ilk 11 kalitesi, süreklilik", ["sonuçlar"]],
  ["team_character", "Takım karakteri (yalnızca biçim, Benjamini–Hochberg)", ["boyutlar", "örnek_takım_karakterleri(xG, tanımlayıcı)"]],
  ["live_replay", "Canlı motor: dakika dakika yeniden oynatma", ["pencereler"]],
  ["inplay_similarity", "Maç içi benzer durum motoru", ["2015_ikinci_yarı", "güncel(dönem_dışı)"]],
  ["markets_study", "1X2 dışı hedefler", null],
  ["scenario_study", "Motivasyon / senaryo motoru", null],
  ["error_research", "Otomatik hata araştırması", null],
];
function pick(d, path) { return path.split(".").reduce((a, k) => (a == null ? a : a[k]), d); }
async function renderResearch() {
  let h = "";
  for (const [f, title, keys] of STUDIES) {
    let d; try { d = await getJSON(`results/${f}.json`); } catch { h += `<h3 style="font-size:15px">${esc(title)}</h3><p class="sub">Sonuç dosyası henüz yok.</p>`; continue; }
    h += `<details><summary><b>${esc(title)}</b></summary>`;
    if (d.not) h += `<p class="sub" style="white-space:pre-line">${esc(d.not)}</p>`;
    const sel = keys ? Object.fromEntries(keys.map((k) => [k, pick(d, k)])) : Object.fromEntries(Object.entries(d).filter(([k]) => k !== "not"));
    h += table(flat(sel).slice(0, 400));
    if (f === "live_replay" && d["örnek_yeniden_oynatmalar"]) {
      for (const ex of d["örnek_yeniden_oynatmalar"]) {
        h += `<p><b>${esc(ex.maç)}</b> (${esc(ex.lig)}) — sonuç: ${esc(ex.sonuç)}</p>` + table(ex.seyir.map((r) => ({ dk: r.dk, skor: r.skor, "temel ev/X/dep": r.temel.map((x) => pct(x, 0)).join(" / "), "genişletilmiş ev/X/dep": r.genişletilmiş.map((x) => pct(x, 0)).join(" / ") })));
      }
    }
    h += "</details>";
  }
  $("resOut").innerHTML = h;
}
showView((location.hash || "#anasayfa").slice(1));
