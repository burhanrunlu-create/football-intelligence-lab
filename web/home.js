// Kullanıcı ekranları: hazır bülten, tekli analizler, kuponlar, skor tahminleri, canlı durum, geçmiş performans, ayarlar.
// Veriler GitHub Actions ile otomatik üretilir (research/bulletin_run.py) ve `prospective-log` dalından okunur.
// Bu ekranlar Python/Pyodide gerektirmez; açılışta yalnızca hazır JSON okunur.

let BUL = null, PERF = null, LIVE = null;
const TR_DAY = { weekday: "short", day: "2-digit", month: "2-digit" };
const OLD_ODDS_H = 24; // bundan eski oranlar "güncel değil" olarak işaretlenir

// Başlama zamanı: bülten UTC değerini (başlama_utc) verir; kullanıcının saat diliminde gösterilir.
function kickoff(s) { return new Date(s.başlama_utc || (s.başlama || "").replace(" ", "T") + "Z"); }
function fmtKick(s) {
  const d = kickoff(s);
  return isNaN(d) ? esc(s.başlama || "–") : d.toLocaleDateString("tr-TR", TR_DAY) + " " + d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
}
function fmtStamp(s) {
  if (!s) return "–";
  const d = new Date(s);
  return isNaN(d) ? s : d.toLocaleString("tr-TR", { dateStyle: "medium", timeStyle: "short" });
}
function hoursAgo(s) { const d = new Date(s); return !s || isNaN(d) ? null : (Date.now() - d.getTime()) / 36e5; }
function sinceText(s) {
  const h = hoursAgo(s);
  if (h == null) return "";
  return h < 1 ? `${Math.max(1, Math.round(h * 60))} dk önce` : h < 48 ? `${h.toFixed(1)} saat önce` : `${(h / 24).toFixed(1)} gün önce`;
}
function minutesText(m) { return m < 1 ? "1 dakikadan az önce" : `${m} dakika önce`; }
const notStarted = (s) => kickoff(s) > new Date();
const relSpan = (r) => (r ? `<span class="rel-${esc(r.düzey)}">${esc(r.düzey)}</span>` : "–");

async function loadBulletin() {
  if (BUL) return BUL;
  const base = logBase();
  if (!base) throw new Error("Bülten adresi bulunamadı (site GitHub Pages dışında açıldı; ?log=<adres> ile verin).");
  const r = await fetch(base + "bulletin/latest.json", { cache: "no-store" });
  if (!r.ok) throw new Error("Bülten henüz üretilmedi. Otomatik iş ilk kez çalıştığında burada görünecek.");
  BUL = await r.json();
  return BUL;
}
async function loadPerf() {
  if (PERF) return PERF;
  const r = await fetch(logBase() + "bulletin/performance.json", { cache: "no-store" });
  if (!r.ok) throw new Error("Henüz performans kaydı yok.");
  PERF = await r.json();
  return PERF;
}
function liveBase() { return new URLSearchParams(location.search).get("live") || "https://futbol-lab-canli.burhan-r-unlu.workers.dev/"; }
async function loadLive(force = false) {
  if (LIVE && !force) return LIVE;
  const r = await fetch(liveBase() + "live", { cache: "no-store" });
  LIVE = await r.json();
  return LIVE;
}

function oddsText(s) {
  if (!s.piyasa_oranı) return `<span class="muted">piyasa oranı yok</span>`;
  const h = hoursAgo(s.oran_zamanı);
  const age = h == null ? "" : h > OLD_ODDS_H ? ` <span class="warn">· ${sinceText(s.oran_zamanı)} alınmış, güncel değil</span>` : ` <span class="muted">· ${sinceText(s.oran_zamanı)}</span>`;
  return `<b>${s.piyasa_oranı.toFixed(2)}</b>${age}`;
}

function selCard(s, open = false) {
  const r = s.model_güvenilirliği;
  return `<div class="sel"><div class="h"><div><b>${esc(s.ev)} – ${esc(s.deplasman)}</b><br><span class="muted">${esc(s.lig)} · ${fmtKick(s)}</span></div>
    <div style="text-align:right"><span class="tag">${esc(s.tür)}</span> <b>${esc(s.seçenek)}</b></div></div>
    <div class="kv"><div><div class="k">Piyasa oranı</div>${oddsText(s)}</div>
      <div><div class="k">Model olasılığı</div><b>${pct(s.olasılık, 0)}</b> <span class="muted">(±${(100 * s.belirsizlik).toFixed(0)})</span></div>
      <div><div class="k">Piyasaya göre</div>${s.piyasa_olasılığı != null ? pct(s.piyasa_olasılığı, 0) : "–"}</div>
      <div><div class="k">Model güvenilirliği</div>${relSpan(r)}</div>
      <div><div class="k">Veri</div>${esc(s.veri_yeterliliği)}</div></div>
    <details ${open ? "open" : ""}><summary>Gerekçeler, istatistikler ve riskler</summary>
      <b style="font-size:13px">Destekleyen veriler</b><ul>${s.gerekçeler.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <b style="font-size:13px">Gerçekleşmemesine yol açabilecekler</b><ul>${(s.riskler.length ? s.riskler : ["Bu maç için öne çıkan ek risk bulunmadı; doğal belirsizlik geçerli."]).map((x) => `<li>${esc(x)}</li>`).join("")}
        <li>Hiçbir sonuç garanti değildir: model bu seçeneğin yaklaşık ${Math.round(100 * (1 - s.olasılık))}/100 durumda gerçekleşmeyeceğini öngörüyor.</li></ul>
      ${r ? `<b style="font-size:13px">Model güvenilirliği neden ${esc(r.düzey)}?</b><ul>${r.açıklama.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      <span class="muted">Model: ${esc(s.model)} · güncellendi ${fmtStamp(s.güncellendi)}</span></details></div>`;
}

function scoreCard(z) {
  return `<div class="sel"><div class="h"><div><b>${esc(z.ev)} – ${esc(z.deplasman)}</b><br><span class="muted">${esc(z.lig)} · ${fmtKick(z)} · ${esc(z.model)}</span></div></div>
    <div style="margin-top:6px"><span class="muted">Maç sonu:</span> ${z.maç_sonu_ilk3.map((x) => `<span class="scorebox"><b>${esc(x.skor)}</b> ${pct(x.olasılık, 0)}</span>`).join("")}</div>
    <div><span class="muted">İlk yarı:</span> ${z.ilk_yarı_ilk3.map((x) => `<span class="scorebox"><b>${esc(x.skor)}</b> ${pct(x.olasılık, 0)}</span>`).join("")}</div>
    <ul>${z.gerekçeler.map((x) => `<li>${esc(x)}</li>`).join("")}<li>${esc(z.belirsizlik)}</li></ul></div>`;
}

function histText(h) {
  if (!h || !h.n) return `<span class="muted">Bu kategoride henüz sonuçlanmış kupon yok.</span>`;
  return `Geçmiş: ${h.n} kupon, ${Math.round(h.isabet * h.n)} tuttu (%${Math.round(100 * h.isabet)}); ortalama birleşik olasılık %${Math.round(100 * h.ort_olasılık)} · parasız birim sonuç ${h.parasız_simülasyon_birim_getiri}`;
}
function couponCard(c, full = true) {
  if (c.durum !== "üretildi") return `<div class="sel"><b>${esc(c.kategori || `${c.hedef_oran} oran`)}</b><p class="muted">Bugün üretilmedi: ${esc(c.neden)}</p><p class="muted">${histText(c.geçmiş)}</p></div>`;
  const started = c.ayaklar.some((l) => !notStarted(l));
  return `<div class="sel"><div class="h"><div><b>${esc(c.kategori || "")}</b><br><span class="muted">${c.ayaklar.length} maç${c.kaydedildi ? ` · kaydedildi ${fmtStamp(c.kaydedildi)}` : ""}${started ? ' · <span class="warn">bazı maçlar başladı</span>' : ""}</span></div>
      <div style="text-align:right">Toplam oran <b>${c.toplam_oran.toFixed(2)}</b></div></div>
    <div class="kv"><div><div class="k">Model birleşik olasılığı</div><b>${pct(c.birleşik_olasılık, 1)}</b></div>
      <div><div class="k">Piyasaya göre</div>${pct(c.piyasaya_göre_birleşik_olasılık, 1)}</div>
      <div><div class="k">Belirsizlik aralığı</div>${pct(c.olasılık_aralığı[0], 1)}–${pct(c.olasılık_aralığı[1], 1)}</div></div>
    <ol style="margin:8px 0 0 18px;padding:0">${c.ayaklar.map((l) => `<li style="margin:0 0 6px"><b>${esc(l.ev)} – ${esc(l.deplasman)}</b> · <b>${esc(l.seçenek)}</b>
      <br><span class="muted">${esc(l.lig)} · ${fmtKick(l)} · model ${pct(l.olasılık, 0)} · piyasa ${pct(l.piyasa_olasılığı, 0)} · oran ${l.piyasa_oranı.toFixed(2)}</span></li>`).join("")}</ol>
    ${full ? `<details><summary>Gerekçeler, belirsizlik ve bağımlılık</summary>
      ${c.gerekçeler ? `<ul>${c.gerekçeler.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      ${c.riskler ? `<b style="font-size:13px">Riskler</b><ul>${c.riskler.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      <b style="font-size:13px">Bağımlılık</b><ul>${c.bağımlılıklar.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <p class="muted">Seçenekler model ile piyasanın uyumlu olduğu tercihlerden yapıldığı için model birleşik olasılığı piyasa değerinden biraz yüksek çıkma eğilimindedir; geçmişte piyasa modelden isabetliydi.</p></details>` : ""}
    <p class="muted">${histText(c.geçmiş)}</p></div>`;
}

function headerText(b) {
  const lg = Object.entries(b.ligler);
  const ok = lg.filter(([, v]) => v.durum === "tamam").length;
  const ot = b.kaynak.oran_zamanı || b.kaynak.fikstür_dosyası_güncelleme;
  const oh = hoursAgo(ot);
  return `<b>Son güncelleme:</b> ${fmtStamp(b.üretildi)} (${sinceText(b.üretildi)}) · ${ok}/${lg.length} lig · ${b.maç_sayısı} maç.<br>
    <span class="muted">Fikstür ve oranlar: ${esc(b.kaynak.fikstür_ve_oranlar)}. Oranlar ${fmtStamp(ot)} tarihli piyasa ortalamasıdır</span>${oh != null && oh > OLD_ODDS_H ? ` <span class="warn">(${sinceText(ot)}; güncel değil, başlama saatine kadar değişmiş olabilir)</span>` : ""}.`;
}

const mainList = (b) => b.seçenekler.filter((s) => s.ana_liste && notStarted(s));

async function renderHome() {
  document.querySelectorAll("#homeQuick button").forEach((x) => x.addEventListener("click", () => {
    if (x.dataset.go === "skor") { $("skorCard").scrollIntoView({ behavior: "smooth" }); return; }
    showView(x.dataset.go); history.replaceState(null, "", "#" + x.dataset.go);
    if (x.dataset.sub) setBulletinTab(x.dataset.sub);
  }));
  try {
    const b = await loadBulletin();
    $("homeHead").innerHTML = headerText(b);
    // Maç başına bir, güvenilirliği düşük olmayan, oranlı tercihler; olasılığa göre ilk 5.
    const best = Object.values(mainList(b).filter((s) => s.model_güvenilirliği && s.model_güvenilirliği.düzey !== "düşük" && s.veri_yeterliliği !== "düşük")
      .reduce((a, s) => ((a[s.match_id] = a[s.match_id] && a[s.match_id].olasılık >= s.olasılık ? a[s.match_id] : s), a), {}))
      .sort((a, c) => c.olasılık - a.olasılık).slice(0, 5);
    $("homeTop").innerHTML = `<p class="muted">Yalnızca gerçek piyasa oranı (≥1,50) olan, başlamamış maçlardan; maç başına bir. Tamamı ve filtreler “Günün bülteni”nde.</p>` +
      (best.length ? best.map((s) => selCard(s)).join("") : "<p>Şu an bu koşulları sağlayan başlamamış maç yok.</p>");
    const sc = b.skor_tahminleri.filter(notStarted);
    $("homeScores").innerHTML = sc.length ? sc.map(scoreCard).join("") : "<p>Şu an skor tahmini koşullarını (yeterli veri, uyumlu modeller) sağlayan başlamamış maç yok.</p>";
    $("homeCoupons").innerHTML = b.kombinasyonlar.map((c) => couponCard(c, false)).join("");
    $("topInfo").textContent = `İstatistiksel araştırma ve parasız simülasyon · son güncelleme ${sinceText(b.üretildi)}. Kesin sonuç veya garanti sunulmaz.`;
  } catch (e) { ["homeHead", "homeTop", "homeScores", "homeCoupons"].forEach((id) => ($(id).innerHTML = `<p class="warn">${esc(e.message)}</p>`)); }
  loadLive().then((d) => { $("homeLive").innerHTML = liveHeadline(d) + ` <a href="#canli">Ayrıntı →</a>`; })
    .catch(() => { $("homeLive").innerHTML = "<p class='muted'>Canlı veri sunucusuna ulaşılamadı.</p>"; });
  loadPerf().then((p) => {
    const rows = [["Bütün tekli tahminler", p.tekil && p.tekil.tüm_zamanlar], ["Oranlı tercih listesi", p.ana_liste && p.ana_liste.tüm_zamanlar]].filter(([, v]) => v && v.n);
    $("homePerf").innerHTML = (rows.length ? rows.map(([k, v]) => `<div>${k}: ${v.n} sonuçlandı · gerçekleşme %${Math.round(100 * v.isabet)} (ortalama olasılık %${Math.round(100 * v.ort_olasılık)})</div>`).join("") : "<p class='muted'>Henüz sonuçlanmış tahmin yok.</p>") +
      ` <a href="#performans">Tüm performans →</a>`;
  }).catch(() => { $("homePerf").innerHTML = "<p class='muted'>Henüz performans kaydı yok.</p>"; });
}
window.addEventListener("hashchange", () => showView((location.hash || "#anasayfa").slice(1)));

function fillSelect(id, vals) { const cur = $(id).value; $(id).innerHTML = `<option value="">Tümü</option>` + vals.map((v) => `<option>${esc(v)}</option>`).join(""); $(id).value = cur; }
function setBulletinTab(t) {
  document.querySelectorAll("#bSub button").forEach((x) => x.classList.toggle("on", x.dataset.b === t));
  $("bListWrap").hidden = t !== "liste";
  $("bAnalyses").hidden = t !== "analiz";
}

function analysisCard(m) {
  if (m.durum !== "tamam") return `<details class="sel"><summary><b>${esc(m.ev)} – ${esc(m.deplasman)}</b> <span class="muted">${esc(m.lig)} · ${fmtKick(m)} · yetersiz veri</span></summary><p class="muted">Bu maç için olasılık üretilmedi (takımların yeterli geçmiş maçı yok).</p></details>`;
  const t = m.temel || {}, sk = m.skor || {};
  const rows = m.seçenekler.map((s) => ({ sonuç: s.seçenek, tür: s.tür, "model olasılığı": pct(s.olasılık, 0), "piyasa oranı": s.piyasa_oranı ? s.piyasa_oranı.toFixed(2) : "yok", belirsizlik: s.belirsizlik_düzeyi }));
  return `<details class="sel"><summary><b>${esc(m.ev)} – ${esc(m.deplasman)}</b> <span class="muted">${esc(m.lig)} · ${fmtKick(m)} · veri ${esc(m.veri_yeterliliği)}</span></summary>
    <div class="kv"><div><div class="k">Güç puanı</div>${Math.round(t.elo_ev)} – ${Math.round(t.elo_dep)}</div><div><div class="k">Gol beklentisi</div>${t.λ_ev} – ${t.λ_dep}</div>
      <div><div class="k">Son 5 maç puanı</div>${t.son5_puan_ev} – ${t.son5_puan_dep}</div><div><div class="k">Son 10 attığı/yediği</div>${t.son10_attığı_ev}/${t.son10_yediği_ev} – ${t.son10_attığı_dep}/${t.son10_yediği_dep}</div></div>
    ${sk.maç_sonu_ilk3 ? `<div class="muted">En olası skorlar: ${sk.maç_sonu_ilk3.map((x) => `${x.skor} (${pct(x.olasılık, 0)})`).join(", ")} · ilk yarı: ${(sk.ilk_yarı_ilk3 || []).map((x) => `${x.skor} (${pct(x.olasılık, 0)})`).join(", ")}</div>` : ""}
    <p class="muted">Doğrulanmış bütün sonuç türlerinin istatistiksel olasılıkları. Oranı olmayanlar yalnızca burada gösterilir; tercih listesine alınmaz.</p>${table(rows)}</details>`;
}

async function renderBulletin() {
  document.querySelectorAll("#bSub button").forEach((x) => x.addEventListener("click", () => setBulletinTab(x.dataset.b)));
  try {
    const b = await loadBulletin();
    $("bInfo").innerHTML = headerText(b) + `<br><span class="muted">Tercih listesinde yalnızca gerçek piyasa oranı 1,50 ve üzeri olan, doğrulanmış ve başlamamış maçlara ait seçenekler yer alır. Piyasa oranı, model olasılığı ve model güvenilirliği ayrı gösterilir.</span>`;
    const all = mainList(b);
    fillSelect("fLig", [...new Set(all.map((s) => s.lig))].sort());
    fillSelect("fTur", [...new Set(all.map((s) => s.seçenek))].sort());
    const dayKey = (s) => kickoff(s).toLocaleDateString("tr-TR", TR_DAY);
    fillSelect("fGun", [...new Set(all.slice().sort((a, c) => kickoff(a) - kickoff(c)).map(dayKey))]);
    const draw = () => {
      const sels = mainList(b);
      const min = Number($("fMin").value) / 100;
      $("fMinV").textContent = "%" + $("fMin").value;
      const [olo, ohi] = $("fOran").value ? $("fOran").value.split("-").map(Number) : [0, 1e9];
      const [hlo, hhi] = $("fSaat").value ? $("fSaat").value.split("-").map(Number) : [0, 24];
      let r = sels.filter((s) => s.olasılık >= min && s.piyasa_oranı >= olo && s.piyasa_oranı < ohi && (!$("fLig").value || s.lig === $("fLig").value)
        && (!$("fTur").value || s.seçenek === $("fTur").value) && (!$("fGun").value || dayKey(s) === $("fGun").value)
        && (() => { const h = kickoff(s).getHours(); return h >= hlo && h < hhi; })()
        && (!$("fGuv").value || ($("fGuv").value === "yüksek" ? s.model_güvenilirliği.düzey === "yüksek" : s.model_güvenilirliği.düzey !== "düşük")));
      const k = $("fSira").value;
      r = k === "saat" ? r.sort((a, c) => kickoff(a) - kickoff(c) || c.olasılık - a.olasılık) : k === "oran" ? r.sort((a, c) => c.piyasa_oranı - a.piyasa_oranı) : r.sort((a, c) => c.olasılık - a.olasılık);
      $("bList").innerHTML = `<p class="muted">${r.length} tercih${r.length > 120 ? " (ilk 120 gösteriliyor; filtreleri daraltın)" : ""}.</p>` + r.slice(0, 120).map((s) => selCard(s)).join("");
    };
    ["fMin", "fOran", "fLig", "fTur", "fGun", "fSaat", "fGuv", "fSira"].forEach((id) => $(id).addEventListener("input", draw));
    draw();
    const ma = (b.maç_analizleri || []).filter(notStarted).sort((a, c) => kickoff(a) - kickoff(c));
    $("bAnalyses").innerHTML = `<p class="muted">${ma.length} başlamamış maç. Her maçta doğrulanmış bütün sonuç türleri, temel istatistikler ve skor dağılımı.</p>` + ma.map(analysisCard).join("");
    const nl = Object.entries(b.ligler).filter(([, v]) => v.durum !== "tamam").map(([k, v]) => `${k}: ${v.durum} (${v.neden || ""})`);
    const gh = b.gösterilmeyen_türler, lw = Object.entries(gh["ligde_kalibrasyonu_zayıf(ECE>0.05)"] || {});
    const noOdds = b.seçenekler.filter((s) => !s.ana_liste).length;
    $("bHidden").innerHTML = `<p>Oranı olmayan veya oranı 1,50'nin altında olan ${noOdds} istatistiksel tahmin tercih listesinde gösterilmez; bunlar “Maç analizleri” sekmesindedir (çifte şans, 0,5/1,5 üst gibi yüksek olasılıklı ama düşük oranlı sonuçlar dahil).</p>` +
      `<p>Geliştirme verisinde doğrulanmadığı için hiç olasılığı gösterilmeyen türler: ${gh["doğrulanmayan_türler"].map(esc).join(", ") || "yok"}.</p>` +
      (lw.length ? `<p>Belirli liglerde kalibrasyonu zayıf olduğu için o liglerde gösterilmeyenler: ${lw.map(([k, v]) => `${esc(k)} (${v.map(esc).join(", ")})`).join(" · ")}</p>` : "") +
      (nl.length ? `<p>Değerlendirilemeyen ligler: ${nl.map(esc).join(" · ")}</p>` : "") +
      (b.ek_ligler ? `<p>Ek ligler (${esc(b.ek_ligler.ülkeler.join(", "))}; ${b.ek_ligler.maç} maç): ${esc(b.ek_ligler.durum)} — ${esc(b.ek_ligler.neden)}</p>` : "") +
      `<p>Başlamış maçlar listeden otomatik çıkarılır.</p>` +
      Object.entries(b.avrupa_kupaları || {}).map(([k, c]) => `<p><b>${esc(k)}</b> (${esc(c.kaynak)}): ${c.yaklaşan.length ? c.yaklaşan.map((m) => `${fmtStamp(m.başlama)} ${esc(m.ev)} – ${esc(m.deplasman)}`).join(" · ") : "önümüzdeki 14 günde maç yok"}. Tahmin üretilmiyor: ${esc(c.neden)}</p>`).join("") +
      (b.kaynak && b.kaynak.kaynak_hataları && b.kaynak.kaynak_hataları.length ? `<p class="warn">Kaynak hataları: ${b.kaynak.kaynak_hataları.map(esc).join(" · ")}</p>` : "");
  } catch (e) { $("bList").innerHTML = `<p class="warn">${esc(e.message)}</p>`; }
}

async function bankrollHtml() {
  let d;
  try { const r = await fetch(logBase() + "bulletin/kasalar.json", { cache: "no-store" }); if (!r.ok) return ""; d = await r.json(); } catch { return ""; }
  if (!d || !d.kasalar) return "";
  const num = (x) => (x == null ? "–" : (x > 0 ? "+" : "") + Number(x).toFixed(1));
  let h = H3("Sanal kasalar (parasız simülasyon)") + `<p class="muted">${esc(d.kural)} ${esc(d.not)}</p>`;
  h += table(Object.entries(d.kasalar).map(([n, a]) => ({ kasa: n, bakiye: a.bakiye.toFixed(1), net: num(a.net), "tuttu/tutmadı": `${a.tuttu}/${a.tutmadı}`, bekleyen: a.bekleyen, isabet: a.isabet == null ? "–" : pct(a.isabet), getiri: a.getiri_oranı == null ? "–" : pct(a.getiri_oranı) })));
  for (const g of d.günler) {
    h += `<details><summary>${esc(g.gün)} · seçimler ${fmtStamp(g.sabitlendi_utc)} sabitlendi</summary>`;
    for (const [n, k] of Object.entries(g.kasalar)) {
      const rows = (k.satırlar.length ? k.satırlar : k.bahisler.map((b) => ({ bahis: b.ayaklar ? b.ayaklar.map((a) => `${a.ev}-${a.deplasman} ${a.seçenek}`).join(" + ") : `${b.ev}-${b.deplasman} ${b.seçenek}`, oran: b.toplam_oran || b.oran, sonuç: "bekliyor" })));
      h += `<p><b>${esc(n)}</b> · gün net ${num(k.net)} · gün sonu ${Number(k.gün_sonu_bakiye).toFixed(1)}${k.bekleyen ? ` · ${k.bekleyen} bekliyor` : ""}</p>` + table(rows.map((x) => ({ bahis: x.bahis, oran: x.oran, sonuç: x.sonuç })));
    }
    h += `</details>`;
  }
  return h;
}

async function renderCoupons() {
  try {
    const b = await loadBulletin();
    $("cList").innerHTML = `<p class="muted">Güncellendi: ${fmtStamp(b.üretildi)}. Gün içindeki ilk kupon kaydedilir ve gün boyunca değişmez; sonuçları Geçmiş Performans'ta değerlendirilir.</p>` + b.kombinasyonlar.map((c) => couponCard(c)).join("");
  } catch (e) { $("cList").innerHTML = `<p class="warn">${esc(e.message)}</p>`; }
  try { const k = await bankrollHtml(); if (k) $("cList").insertAdjacentHTML("beforeend", k); } catch {}
}

// ---- Canlı analiz (Cloudflare işçisi; kaynak duraklatılmışsa açıkça söylenir) ----
const pair = (v) => (v ? `${v[0] ?? "–"} – ${v[1] ?? "–"}` : "–");
const EV_TR = { gol: "gol", kart: "sarı kart", kırmızı: "kırmızı kart", değişiklik: "oyuncu değişikliği", diğer: "olay" };
function liveHeadline(d) {
  if (d.kaynak_durumu && d.kaynak_durumu !== "etkin") return `<p class="bad"><b>Canlı veri şu an kapalı.</b> ${esc(d.kaynak_nedeni || d.neden || "")}</p>`;
  const n = (d.matches || []).length;
  return n ? `<p>${n} maç izleniyor · son veri ${minutesText(Math.round((Date.parse(d.şimdi) - Date.parse(d.polled_at)) / 60000))} alındı.</p>` : `<p>${esc(d.durum === "tamam" ? "İzlenen liglerde şu an devam eden maç yok." : d.durum || "Devam eden maç yok.")}</p>`;
}
function liveCard(m) {
  const c = m.canlı;
  let h = `<div class="sel"><div class="h"><div><b>${esc(m.ev)} ${m.skor[0]} – ${m.skor[1]} ${esc(m.deplasman)}</b><br><span class="muted">${esc(m.ülke)} · ${esc(m.lig)}</span></div>
    <div style="text-align:right"><span class="tag">${esc(m.durum === "devre arası" ? "devre arası" : m.dakika + ". dk")}</span></div></div>
    <div class="muted">Skor ve olaylar ${minutesText(m.veri_yaşı_dk)} alındı${m.veri_yaşı_dk > 20 ? ' · <span class="warn">güncel değil</span>' : ""}.</div>`;
  if (c) {
    const p = c["ev/beraberlik/deplasman"], pre = c.maç_öncesi, ng = c.sonraki_gol;
    h += `<div class="kv"><div><div class="k">Ev</div><b>${pct(p[0], 0)}</b>${pre ? ` <span class="muted">(önce ${pct(pre[0], 0)})</span>` : ""}</div>
      <div><div class="k">Beraberlik</div><b>${pct(p[1], 0)}</b>${pre ? ` <span class="muted">(önce ${pct(pre[1], 0)})</span>` : ""}</div>
      <div><div class="k">Deplasman</div><b>${pct(p[2], 0)}</b>${pre ? ` <span class="muted">(önce ${pct(pre[2], 0)})</span>` : ""}</div>
      <div><div class="k">Kalan sürede gol</div><b>${pct(c.kalan_sürede_gol, 0)}</b></div></div>
      ${ng ? `<div class="muted">Sonraki gol: ${esc(m.ev)} ${pct(ng[0], 0)} · gol olmaz ${pct(ng[1], 0)} · ${esc(m.deplasman)} ${pct(ng[2], 0)}</div>` : ""}
      <div class="muted">Maç sonu skor dağılımı: ${(c.skor_dağılımı || c.en_olası_skorlar).slice(0, 5).map((x) => `${x.skor} (${pct(x.olasılık, 0)})`).join(", ")}</div>
      <details><summary>Olasılıklar neden değişti?</summary><ul>${c.gerekçe.map((x) => `<li>${esc(x)}</li>`).join("")}</ul><p class="muted">${esc(c.not)}</p></details>`;
  }
  const st = m.istatistik;
  if (st) h += `<details><summary>Maç istatistikleri (${minutesText(st.yaş_dk)} alındı)</summary>${table(Object.entries(st).filter(([k]) => !["alındı", "yaş_dk"].includes(k)).map(([k, v]) => ({ ölçüt: k, ev: v[0] ?? "–", deplasman: v[1] ?? "–" })))}</details>`;
  h += `<div class="muted">Kart: sarı ${pair(m.sarı)}, kırmızı ${pair(m.kırmızı)} · Oyuncu değişikliği ${pair(m.değişiklik)}</div>`;
  if ((m.olaylar || []).length) h += `<details><summary>Olaylar (${m.olaylar.length})</summary><ul>${m.olaylar.map((e) => `<li>${esc(e.dk)}' ${esc(e.takım)} · ${esc(EV_TR[e.tür] || e.tür)} ${esc(e.ayrıntı)} ${esc(e.oyuncu)}</li>`).join("")}</ul></details>`;
  if (m.eksik_oyuncular && m.eksik_oyuncular.length) h += `<details><summary>Sakat / cezalı oyuncular (${m.eksik_oyuncular.length})</summary><ul>${m.eksik_oyuncular.map((x) => `<li>${esc(x.takım)}: ${esc(x.oyuncu)} — ${esc(x.neden)}</li>`).join("")}</ul><p class="muted">Bilgi amaçlıdır; olasılığa katılmaz.</p></details>`;
  if (m.eksikler.length) h += `<div class="warn" style="font-size:13px;margin-top:6px">${m.eksikler.map(esc).join("<br>")}</div>`;
  return h + "</div>";
}

async function renderLive() {
  let h = "";
  try {
    const d = await loadLive(true);
    h += liveHeadline(d);
    if (d.kaynak_durumu === "etkin") {
      h += `<p class="muted">Kaynak: ${esc(d.kaynak)}. Veriler ${d.aralık_dk ? `yaklaşık her ${d.aralık_dk} dakikada` : "maç saatlerinde"} otomatik alınır${d.bütçe ? ` (günlük sorgu sınırı ${d.bütçe.günlük}; bugün kalan ${d.bütçe.kalan})` : ""}. Ekran anlık değildir; her maçta verinin kaç dakika önce alındığı yazar.</p>`;
      h += (d.matches || []).slice().sort((a, c) => (c.bülten_eşleşmesi ? 1 : 0) - (a.bülten_eşleşmesi ? 1 : 0) || c.dakika - a.dakika).map(liveCard).join("");
    } else {
      h += `<p>Bu süre içinde canlı olasılık üretilmiyor. Tarihsel maç tekrarları gerçek canlı maç gibi gösterilmez; canlı modelin tarihsel testleri Ayarlar → Araştırma Merkezi'ndedir.</p>`;
    }
  } catch (e) { h += `<p class="warn">Canlı veri sunucusuna ulaşılamadı (${esc(e.message)}). Bülten ve diğer bölümler etkilenmez.</p>`; }
  h += `<details><summary>Canlı analiz nasıl çalışır?</summary><ul>
    <li>Olasılıklar: maç öncesi gol beklentisi + skor + kırmızı kart + kalan süre. Bu model StatsBomb olay verisiyle dakika dakika yeniden oynatmada sade modelden iyi çıktı.</li>
    <li>Şut, gerçek xG, topa sahip olma ve son 5/10/15 dakika ivmesi gösterilir ama olasılığa katılmaz: yeniden oynatma testinde iyileştirme ayırt edilemedi.</li>
    <li>Gösterilenler: maç sonucu ve maç öncesine göre değişimi, kalan sürede gol, sonraki gol, maç sonu skor dağılımı, değişimin gerekçesi, veri yaşı.</li>
    <li>Canlı tahminler 15/30/45/60/75/85. dakikalarda kaydedilir ve maç bitince Geçmiş Performans'ta ayrı değerlendirilir.</li>
    <li>Veri kaynağı değiştirilebilir bir modüldür; kaynak kapalıyken hiçbir dış sorgu yapılmaz.</li></ul></details>`;
  $("liveStatus").innerHTML = h;
}

// ---- Geçmiş performans ----
function summaryRows(o) {
  return Object.entries(o || {}).map(([k, v]) => ({ dönem: k.replaceAll("_", " "), n: v.n, "gerçekleşme": v.n ? pct(v.isabet) : "–", "ort. olasılık": v.n ? pct(v.ort_olasılık) : "–", Brier: v.brier ?? "–", "log-loss": v.log_loss ?? "–" }));
}
const H3 = (t) => `<h3 style='font-size:15px'>${t}</h3>`;

async function dailyTestsHtml() {
  let d;
  try { const r = await fetch(logBase() + "bulletin/daily_tests.json", { cache: "no-store" }); if (!r.ok) return ""; d = await r.json(); } catch { return ""; }
  if (!d || !d.length) return "";
  let h = H3("Günlük kör testler") + `<p class="muted">Her gün tahminler sabitlenir (SHA-256 ile mühürlenir), sonuçlar ayrı kaynaklardan alınır ve sonradan karşılaştırılır.
    <b>Maç önü kayıt</b> maç başlamadan kaydedilmiştir; <b>sonradan üretilmiş kör tahmin</b> maç sırasında/sonrasında yalnızca maç önü verilerle üretilmiştir ve ayrı tutulur. Tek günlük sonuçlar kesin başarı/başarısızlık kanıtı değildir.</p>`;
  for (const r of d.slice().reverse()) {
    const t = r.tahminler || {}, m = r.maç_sonucu_1x2 || {}, pq = r.piyasa_referansı || {}, sk = (r.skor || {}).maç_sonu || {}, si = (r.skor || {}).ilk_yarı || {};
    const ks = r.sonuç_kaynakları || {};
    h += `<details class="card"><summary><b>${esc(r.gün)}</b> · kesit ${fmtStamp(r.kesit_utc)} · sonuçlanan ${r.sonuçlanan_maç}/${r.maç} maç${t.n ? ` · isabet ${pct(t.isabet)} (${t.başarılı}/${t.n})` : ""}</summary>`;
    h += `<p class="muted">${esc(r.bütünlük)}. Sonuç kaynakları: ${Object.entries(ks.işçi_kaynak_durumu || {}).map(([k, v]) => `${esc(k)}: ${esc(v)}`).join("; ") || "–"}; Wikipedia: ${ks.Wikipedia ?? 0} maç (CC BY-SA 4.0, Wikipedia katkıcıları; yalnızca maç sonu skoru); football-data.co.uk: ${ks["football-data.co.uk"] ?? 0} maç.
      Bekleyen: ${r.bekleyen_maç ?? 0} maç (sonuç izinli kaynaklarda henüz yok).${(r.çelişkili_maçlar || []).length ? ` Kaynaklar çelişkili, değerlendirilmeyen: ${r.çelişkili_maçlar.map(esc).join(", ")}.` : ""}</p>`;
    if (t.n) {
      h += table([{ "tahmin": t.n, başarılı: t.başarılı, başarısız: t.başarısız, isabet: pct(t.isabet), "ort. olasılık": pct(t.ort_olasılık), Brier: t.Brier, "log-loss": t.log_loss }]);
      h += table(Object.entries(r.sonuç_türüne_göre || {}).filter(([, v]) => v.n).map(([k, v]) => ({ tür: k, n: v.n, isabet: pct(v.isabet), "ort. olasılık": pct(v.ort_olasılık), Brier: v.Brier })));
      if (m.n) h += table([{ "1X2 maç": m.n, "model RPS": m.RPS, "piyasa RPS": pq.piyasa_RPS ?? "–", "model log-loss": m.log_loss, "piyasa log-loss": pq.piyasa_log_loss ?? "–" }]);
      if (sk.n) h += table([{ skor: "maç sonu", n: sk.n, "birinci skor": pct(sk.birinci_skor_isabeti), "ilk üç": pct(sk.ilk_üç_kapsama), "ilk üç ort. olasılık": pct(sk.ilk_üç_ort_olasılık) },
        ...(si.n ? [{ skor: "ilk yarı", n: si.n, "birinci skor": pct(si.birinci_skor_isabeti), "ilk üç": pct(si.ilk_üç_kapsama), "ilk üç ort. olasılık": pct(si.ilk_üç_ort_olasılık) }] : [])]);
      h += "<details><summary>Olasılık ve oran aralıkları</summary>" + table((r.olasılık_aralığı || []).map((c) => ({ "olasılık": c.aralık, n: c.n, "ort.": pct(c.ort_olasılık), gerçekleşme: pct(c.gerçekleşme) }))) +
        table((r.oran_aralığı || []).map((c) => ({ "oran": c.oran, n: c.n, "model ort.": pct(c.ort_olasılık), gerçekleşme: pct(c.gerçekleşme) }))) + "</details>";
      h += "<details><summary>Maç maç</summary>" + table((r.maçlar || []).map((e) => ({ maç: `${e.ev} – ${e.deplasman}`, lig: e.lig, "tahmin türü": e.tahmin_türü, tahmin: e.model_tahmini || "–", olasılık: e.olasılık != null ? pct(e.olasılık) : "–",
        "oranlar (1/X/2)": (e.piyasa_1x2_oranları || []).map((x) => x ?? "–").join(" / "), sonuç: e.sonuç, durum: e.başarılı == null ? "–" : e.başarılı ? "tuttu" : "tutmadı", "olası neden": e.olası_neden || "", "skor ilk üç": (e.skor_ilk3 || []).join(", "),
        kaynak: (e.sonuç_kaynakları || []).map((x) => x.kaynak).join(", ") }))) + "</details>";
      if ((r.hata_incelemeleri || []).length) h += "<details><summary>Hata incelemeleri: neden tutmadı?</summary><p class='muted'>Önce oranlı tercihler. Nedenler maç istatistiklerinden (isabetli şut, kırmızı kart), tahmin anı ile kapanış oranı farkından ve takımların son 5 maçından aranır; istatistik yayımlanmadıysa “açıklanamadı” yazar ve sonra yeniden incelenir.</p>" +
        table(r.hata_incelemeleri.map((x) => ({ maç: x.maç, tahmin: x.tahmin, olasılık: pct(x.olasılık), oran: x.oran ?? "–", sonuç: x.sonuç, "ana neden": x.ana_neden, kanıt: (x.bulgular || []).map((b) => b.kanıt).join(" · ") }))) + "</details>";
      if (r.hata_nedenleri && Object.keys(r.hata_nedenleri).length) h += table(Object.entries(r.hata_nedenleri).map(([k, v]) => ({ "başarısızlık nedeni (kural tabanlı)": k, adet: v })));
    }
    const kc = r.kayıtlı_kuponlar || [];
    if (kc.length) h += `<p class="muted">Maç önü kaydedilmiş simülasyon kuponları: ${kc.map((c) => `${c.hedef} hedef → ${c.toplam_oran} oran: ${c.sonuç}`).join(" · ")}. Geçmişe dönük kupon üretilmez.</p>`;
    h += `<p class="muted">Test edilemeyenler: ${(r.test_edilemeyenler || []).map(esc).join(" ")}</p></details>`;
  }
  return h;
}

async function errorScanHtml() {
  let e;
  try { const r = await fetch(logBase() + "bulletin/error_scan.json", { cache: "no-store" }); if (!r.ok) return ""; e = await r.json(); } catch { return ""; }
  if (!e || !e.n) return "";
  const g = (e.gruplar || []).filter((x) => x.p_değeri != null).slice(0, 14);
  return H3("Sistematik hata taraması") + `<p class="muted">${e.gün} gün, ${e.n} sonuçlanmış model tahmini. Model bir grupta sürekli fazla iyimser/temkinli mi? ${esc(e.yöntem)}. ${esc(e.uyarı)}</p>` +
    table(g.map((x) => ({ boyut: x.boyut, grup: x.grup, n: x.n, "ort. olasılık": pct(x.ort_olasılık), gerçekleşme: pct(x.gerçekleşme), sapma: (x.sapma > 0 ? "+" : "") + (100 * x.sapma).toFixed(1) + " puan", q: x.q, durum: x.durum })));
}

async function renderPerformance() {
  try {
    const p = await loadPerf();
    let h = (await dailyTestsHtml()) + (await errorScanHtml()) + `<p class="muted">Güncellendi: ${fmtStamp(p.güncellendi)}. ${esc(p.not)} Bekleyen (sonucu henüz yayımlanmamış) tekli tahmin: ${p.bekleyen_tekil ?? 0}.</p>`;
    h += H3("Oranlı tercih listesi") + (p.ana_liste ? table(summaryRows(p.ana_liste)) : "<p class='muted'>Henüz sonuçlanmış oranlı tercih yok (yeni liste biçimi).</p>");
    h += H3("Bütün tekli tahminler") + table(summaryRows(p.tekil));
    if (p.kalibrasyon) h += H3("Model olasılığı aralığına göre") + "<p class='muted'>Model %70 dediğinde gerçekten yaklaşık %70 sıklıkta gerçekleşiyor mu?</p>" +
      table(p.kalibrasyon.map((c) => ({ dilim: c.dilim, n: c.n, "ort. olasılık": pct(c.ort_olasılık), gerçekleşme: pct(c.gerçekleşme) })));
    if (p.oran_aralığı) h += H3("Piyasa oranı aralığına göre") + table(p.oran_aralığı.filter((c) => c.n).map((c) => ({ "oran aralığı": c.aralık, n: c.n, "model ort.": pct(c.ort_olasılık), "piyasa ort.": pct(c.piyasa_ort_olasılık), gerçekleşme: pct(c.gerçekleşme), "parasız birim sonuç": c.parasız_birim_sonuç })));
    if (p.tekil_tür) h += H3("Sonuç türüne göre") + table(Object.entries(p.tekil_tür).map(([k, v]) => ({ tür: k, n: v.n, gerçekleşme: pct(v.isabet), "ort. olasılık": pct(v.ort_olasılık), Brier: v.brier })));
    if (p.tekil_lig) h += "<details><summary>Lige göre</summary>" + table(Object.entries(p.tekil_lig).map(([k, v]) => ({ lig: k, n: v.n, gerçekleşme: pct(v.isabet), "ort. olasılık": pct(v.ort_olasılık), Brier: v.brier }))) + "</details>";
    h += H3("Simülasyon kuponları (3 civarı · 5 civarı · 15 ve üzeri)") + (p.kombinasyon && Object.keys(p.kombinasyon).length ?
      table(Object.entries(p.kombinasyon).map(([k, v]) => ({ kategori: k, n: v.n, tutan: v.n ? pct(v.isabet) : "–", "ort. birleşik olasılık": v.n ? pct(v.ort_olasılık) : "–", "ort. oran": v.ort_toplam_oran, "parasız birim sonuç": v.parasız_simülasyon_birim_getiri }))) : "<p class='muted'>Sonuçlanmış kupon yok.</p>");
    h += H3("Skor tahminleri") + (p.skor && p.skor.n ? table([{ n: p.skor.n, "birinci skor isabeti": pct(p.skor.birinci_skor_isabeti), "birinci skor ort. olasılık": pct(p.skor.birinci_skor_ort_olasılık),
      "ilk üç kapsama": pct(p.skor.ilk_üç_kapsama), "ilk üç ort. olasılık": pct(p.skor.ilk_üç_ort_olasılık), "İY birinci isabet": pct(p.skor.ilk_yarı_birinci_isabet), "İY ilk üç kapsama": pct(p.skor.ilk_yarı_ilk_üç_kapsama) }]) : "<p class='muted'>Sonuçlanmış skor tahmini yok.</p>");
    const cl = p.canlı || {};
    h += H3("Canlı tahminler") + (cl.durum === "tamam" ?
      table([["tümü", cl.tüm], ...Object.entries(cl.kontrol_dakikası || {})].map(([k, v]) => ({ kontrol: k, n: v.n, "1X2 isabet": pct(v.isabet), RPS: v.RPS, Brier: v.Brier, "log-loss": v.log_loss, "skor ilk üç kapsama": pct(v.skor_ilk3_kapsama) }))) +
      `<p class="muted">${esc(cl.not)} Bekleyen: ${cl.bekleyen ?? 0}.</p>` : `<p class="muted">${esc(cl.not || "Canlı kayıt yok.")}</p>`);
    if (p.hata_sınıfları) h += H3("Başarısız tahminlerin sınıflandırması") + table(Object.entries(p.hata_sınıfları).map(([k, v]) => ({ sınıf: k, adet: v }))) + `<p class="muted">${esc(p.hata_sınıfları_not)}</p>`;
    if (p.son_sonuçlananlar && p.son_sonuçlananlar.length) h += "<details><summary>Son sonuçlanan tekli tahminler (başarısızlar dahil)</summary>" +
      table(p.son_sonuçlananlar.slice().reverse().map((r) => ({ saat: fmtKick(r), maç: `${r.ev} – ${r.deplasman}`, seçenek: r.seçenek, olasılık: pct(r.olasılık, 0), sonuç: r.y ? "tuttu" : "tutmadı" }))) + "</details>";
    $("pOut").innerHTML = h;
  } catch (e) { $("pOut").innerHTML = `<p class="warn">${esc(e.message)}</p>`; }
}

async function renderSettings() {
  let h = `<p>Bu sitede veri yükleme, maç seçme veya elle hesaplama gerekmez. Bülten, kuponlar ve performans GitHub Actions'ta otomatik üretilir ve kaydedilir.</p>`;
  try {
    const b = await loadBulletin();
    let live = "bilinmiyor";
    try { const d = await loadLive(); live = d.kaynak_durumu === "etkin" ? `etkin (${d.kaynak})` : `${d.kaynak_durumu}: ${d.kaynak_nedeni || ""}`; } catch { /* ulaşılamadı */ }
    h += table([{ ayar: "Son bülten", değer: `${fmtStamp(b.üretildi)} (${sinceText(b.üretildi)})` }, { ayar: "Kod sürümü", değer: b.kod },
      { ayar: "Fikstür ve oran kaynağı", değer: `${b.kaynak.fikstür_ve_oranlar} · oranlar ${fmtStamp(b.kaynak.oran_zamanı || b.kaynak.fikstür_dosyası_güncelleme)}` },
      { ayar: "Canlı veri", değer: live }, { ayar: "Değerlendirilen ligler", değer: Object.keys(b.ligler).length }]);
  } catch (e) { h += `<p class="warn">${esc(e.message)}</p>`; }
  $("setOut").innerHTML = h;
  $("rcLinks").innerHTML = [...document.querySelectorAll("#rcNav button")].map((b) => `<button data-go="${b.dataset.view}">${esc(b.textContent)}</button>`).join("");
  $("rcLinks").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { showView(b.dataset.go); history.replaceState(null, "", "#" + b.dataset.go); }));
}

// Canlı ekran açıkken 2 dakikada bir sessizce yenilenir; bültende başlamış maçlar her dakika listeden düşer.
setInterval(() => { const el = $("liveStatus"); if (el && el.offsetParent !== null) renderLive(); }, 120000);
setInterval(() => { const el = $("bList"); if (el && el.offsetParent !== null) $("fMin").dispatchEvent(new Event("input")); }, 60000);
