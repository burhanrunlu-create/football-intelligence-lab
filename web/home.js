// Kullanıcı ekranları: hazır bülten, kuponlar, canlı durum, geçmiş performans, ayarlar.
// Veriler GitHub Actions ile otomatik üretilir (research/bulletin_run.py) ve `prospective-log` dalından okunur.
// Bu ekranlar Python/Pyodide gerektirmez; açılışta yalnızca hazır JSON okunur.

let BUL = null, PERF = null;
const TR_DAY = { weekday: "short", day: "2-digit", month: "2-digit" };

function fmtTime(s) {
  if (!s) return "–";
  const d = new Date(s.replace(" ", "T") + (s.length <= 16 ? ":00" : ""));
  return isNaN(d) ? s : d.toLocaleDateString("tr-TR", TR_DAY) + " " + s.slice(11, 16);
}
function fmtStamp(s) {
  if (!s) return "–";
  const d = new Date(s);
  return isNaN(d) ? s : d.toLocaleString("tr-TR", { dateStyle: "medium", timeStyle: "short" });
}
function ageText(s) {
  const d = new Date(s);
  if (isNaN(d)) return "";
  const h = (Date.now() - d.getTime()) / 36e5;
  return h < 1 ? `${Math.round(h * 60)} dk önce` : h < 48 ? `${h.toFixed(1)} saat önce` : `${(h / 24).toFixed(1)} gün önce`;
}
const levelClass = (x) => ({ düşük: "ok", yüksek: "ok", orta: "warn" }[x] || "bad");
const uncClass = (x) => ({ düşük: "ok", orta: "warn", yüksek: "bad" }[x] || "");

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

function selCard(s, open = false) {
  const mk = s.piyasa_oranı ? `${s.piyasa_oranı.toFixed(2)} <span class="muted">(piyasa olasılığı ${pct(s.piyasa_olasılığı, 0)})</span>` :
    (s.piyasa_olasılığı != null ? `<span class="muted">oran yok · 1X2 oranlarından piyasa olasılığı ${pct(s.piyasa_olasılığı, 0)}</span>` : `<span class="muted">kaynakta oran yok</span>`);
  return `<div class="sel"><div class="h"><div><b>${esc(s.ev)} – ${esc(s.deplasman)}</b><br><span class="muted">${esc(s.lig)} · ${fmtTime(s.başlama)}</span></div>
    <div style="text-align:right"><span class="tag">${esc(s.tür)}</span> <b>${esc(s.seçenek)}</b><div class="p">${pct(s.olasılık, 0)}</div></div></div>
    <div class="muted">Piyasa oranı: ${mk} · Belirsizlik: <span class="${uncClass(s.belirsizlik_düzeyi)}">${esc(s.belirsizlik_düzeyi)} (±${(100 * s.belirsizlik).toFixed(0)} puan)</span>
      · Veri: <span class="${levelClass(s.veri_yeterliliği)}">${esc(s.veri_yeterliliği)}</span> · Model: ${esc(s.model)}${/^(MS|ÇŞ)/.test(s.seçenek) && /sınanmadı/.test(s.lig_sürüm_durumu || "") ? ' · <span class="warn">ligde kilitli testle sınanmadı</span>' : ""}</div>
    <details ${open ? "open" : ""}><summary>Gerekçeler ve riskler</summary>
      <b style="font-size:13px">Destekleyen veriler</b><ul>${s.gerekçeler.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <b style="font-size:13px">Gerçekleşmemesine yol açabilecekler</b><ul>${(s.riskler.length ? s.riskler : ["Bu maç için öne çıkan ek risk bulunmadı; doğal belirsizlik geçerli."]).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <span class="muted">Güncellendi: ${fmtStamp(s.güncellendi)}</span></details></div>`;
}

function scoreCard(z) {
  return `<div class="sel"><div class="h"><div><b>${esc(z.ev)} – ${esc(z.deplasman)}</b><br><span class="muted">${esc(z.lig)} · ${fmtTime(z.başlama)} · ${esc(z.model)}</span></div></div>
    <div style="margin-top:6px"><span class="muted">Maç sonu:</span> ${z.maç_sonu_ilk3.map((x) => `<span class="scorebox"><b>${esc(x.skor)}</b> ${pct(x.olasılık, 0)}</span>`).join("")}</div>
    <div><span class="muted">İlk yarı:</span> ${z.ilk_yarı_ilk3.map((x) => `<span class="scorebox"><b>${esc(x.skor)}</b> ${pct(x.olasılık, 0)}</span>`).join("")}</div>
    <ul>${z.gerekçeler.map((x) => `<li>${esc(x)}</li>`).join("")}<li>${esc(z.belirsizlik)}</li></ul></div>`;
}

function couponCard(c) {
  if (c.durum !== "üretildi") return `<div class="sel"><b>En az ${c.hedef_oran} oran</b><p class="muted">Üretilmedi: ${esc(c.neden)}</p></div>`;
  return `<div class="sel"><div class="h"><b>En az ${c.hedef_oran} oran</b><div style="text-align:right">Toplam oran <b>${c.toplam_oran.toFixed(2)}</b><div class="p">${pct(c.birleşik_olasılık, 1)}</div></div></div>
    <div class="muted">Birleşik olasılık (model) ${pct(c.birleşik_olasılık, 1)} · belirsizlik aralığı ${pct(c.olasılık_aralığı[0], 1)}–${pct(c.olasılık_aralığı[1], 1)}${c.piyasaya_göre_birleşik_olasılık != null ? ` · piyasaya göre ${pct(c.piyasaya_göre_birleşik_olasılık, 1)}` : ""}</div>
    <ol style="margin:8px 0 0 18px;padding:0">${c.ayaklar.map((l) => `<li style="margin:0 0 6px"><b>${esc(l.ev)} – ${esc(l.deplasman)}</b> · <b>${esc(l.seçenek)}</b>
      <br><span class="muted">${esc(l.lig)} · ${fmtTime(l.başlama)} · model ${pct(l.olasılık, 0)} · oran ${l.piyasa_oranı.toFixed(2)}</span></li>`).join("")}</ol>
    <p class="muted">Bağımlılıklar: ${c.bağımlılıklar.map(esc).join(" ")}</p></div>`;
}

function headerText(b) {
  const lg = Object.entries(b.ligler);
  const ok = lg.filter(([, v]) => v.durum === "tamam").length;
  return `<b>Son güncelleme:</b> ${fmtStamp(b.üretildi)} (${ageText(b.üretildi)}) · ${ok}/${lg.length} lig değerlendirildi · ${b.maç_sayısı} maç.<br>
    <span class="muted">Fikstür ve oranlar: ${esc(b.kaynak.fikstür_ve_oranlar)} (dosya güncellemesi ${fmtStamp(b.kaynak.fikstür_dosyası_güncelleme)}). ${esc(b.kaynak.oran_notu)} ${esc(b.kaynak.saat_notu)}</span>`;
}

async function renderHome() {
  try {
    const b = await loadBulletin();
    $("homeHead").innerHTML = headerText(b);
    const sels = b.seçenekler;
    const best = Object.values(sels.reduce((a, s) => ((a[s.match_id] = a[s.match_id] && a[s.match_id].olasılık >= s.olasılık ? a[s.match_id] : s), a), {}))
      .filter((s) => s.veri_yeterliliği !== "düşük").sort((a, c) => c.olasılık - a.olasılık).slice(0, 6);
    $("homeStats").innerHTML = [["Değerlendirilen maç", b.maç_sayısı], ["Yayınlanan seçenek", sels.length], ["Olasılığı gösterilmeyen tür", b.gösterilmeyen_türler["doğrulanmayan_türler"].length],
      ["Canlı veri", b.canlı.durum]].map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="big">${esc(v)}</div></div>`).join("");
    $("homeTop").innerHTML = `<p class="muted">Her maçın en olası doğrulanmış seçeneği (maç başına bir). Tümü için “Günün Bülteni”.</p>` + (best.length ? best.map((s) => selCard(s)).join("") : "<p>Bugün için yeterli verili maç yok.</p>");
    $("homeScores").innerHTML = b.skor_tahminleri.length ? b.skor_tahminleri.map(scoreCard).join("") : "<p>Bugün skor tahmini koşullarını (yeterli veri, uyumlu modeller) sağlayan maç yok.</p>";
    $("homeCoupons").innerHTML = b.kombinasyonlar.map(couponCard).join("");
    $("topInfo").textContent = `İstatistiksel araştırma ve parasız simülasyon · son güncelleme ${ageText(b.üretildi)}. Kesin sonuç veya garanti sunulmaz.`;
  } catch (e) { ["homeHead", "homeTop", "homeScores", "homeCoupons"].forEach((id) => ($(id).innerHTML = `<p class="warn">${esc(e.message)}</p>`)); }
}

function fillSelect(id, vals) { $(id).innerHTML = `<option value="">Tümü</option>` + vals.map((v) => `<option>${esc(v)}</option>`).join(""); }

async function renderBulletin() {
  try {
    const b = await loadBulletin();
    $("bInfo").innerHTML = headerText(b) + `<br><span class="muted">Yalnızca geliştirme verisinde doğrulanmış sonuç türleri gösterilir (log-loss tabandan anlamlı iyi ve kalibrasyon hatası ≤ %3). Varsayılan sıralama olasılığa göredir.</span>`;
    const sels = b.seçenekler;
    fillSelect("fLig", [...new Set(sels.map((s) => s.lig))].sort());
    fillSelect("fTur", [...new Set(sels.map((s) => s.tür))].sort());
    fillSelect("fGun", [...new Set(sels.map((s) => s.başlama.slice(0, 10)))].sort());
    const draw = () => {
      const min = Number($("fMin").value) / 100;
      $("fMinV").textContent = "%" + $("fMin").value;
      let r = sels.filter((s) => s.olasılık >= min && (!$("fLig").value || s.lig === $("fLig").value) && (!$("fTur").value || s.tür === $("fTur").value)
        && (!$("fGun").value || s.başlama.startsWith($("fGun").value))
        && (!$("fVeri").value || ($("fVeri").value === "yüksek" ? s.veri_yeterliliği === "yüksek" : s.veri_yeterliliği !== "düşük"))
        && (!$("fBel").value || ($("fBel").value === "düşük" ? s.belirsizlik_düzeyi === "düşük" : s.belirsizlik_düzeyi !== "yüksek")));
      r = $("fSira").value === "saat" ? r.sort((a, c) => a.başlama.localeCompare(c.başlama) || c.olasılık - a.olasılık) : r.sort((a, c) => c.olasılık - a.olasılık);
      $("bList").innerHTML = `<p class="muted">${r.length} seçenek${r.length > 150 ? " (ilk 150 gösteriliyor; filtreleri daraltın)" : ""}.</p>` + r.slice(0, 150).map((s) => selCard(s)).join("");
    };
    ["fMin", "fLig", "fTur", "fGun", "fVeri", "fBel", "fSira"].forEach((id) => $(id).addEventListener("input", draw));
    draw();
    const nl = Object.entries(b.ligler).filter(([, v]) => v.durum !== "tamam").map(([k, v]) => `${k}: ${v.durum} (${v.neden || ""})`);
    const gh = b.gösterilmeyen_türler, lw = Object.entries(gh["ligde_kalibrasyonu_zayıf(ECE>0.05)"] || {});
    $("bHidden").innerHTML = `<p>Geliştirme verisinde doğrulanmadığı için olasılığı gösterilmeyen türler: ${gh["doğrulanmayan_türler"].map(esc).join(", ") || "yok"}.</p>` +
      (lw.length ? `<p>Belirli liglerde kalibrasyonu zayıf olduğu için o liglerde gösterilmeyenler: ${lw.map(([k, v]) => `${esc(k)} (${v.map(esc).join(", ")})`).join(" · ")}</p>` : "") +
      (nl.length ? `<p>Değerlendirilemeyen ligler: ${nl.map(esc).join(" · ")}</p>` : "") +
      (b.ek_ligler ? `<p>Ek ligler (${esc(b.ek_ligler.ülkeler.join(", "))}; ${b.ek_ligler.maç} maç): ${esc(b.ek_ligler.durum)} — ${esc(b.ek_ligler.neden)}</p>` : "") +
      `<p>Yetersiz veri nedeniyle olasılık üretilmeyen maçlar: ${b.maçlar.filter((m) => m.veri_yeterliliği === "yetersiz").map((m) => esc(m.ev + " – " + m.deplasman)).join(", ") || "yok"}.</p>`;
  } catch (e) { $("bList").innerHTML = `<p class="warn">${esc(e.message)}</p>`; }
}

async function renderCoupons() {
  try {
    const b = await loadBulletin();
    $("cList").innerHTML = `<p class="muted">Güncellendi: ${fmtStamp(b.üretildi)}. Birleşik olasılık, farklı maçların birbirinden bağımsız olduğu varsayımıyla çarpımdır; aralık her seçeneğin belirsizliğinden gelir.</p>` + b.kombinasyonlar.map(couponCard).join("");
  } catch (e) { $("cList").innerHTML = `<p class="warn">${esc(e.message)}</p>`; }
}

// Canlı veri: Cloudflare Workers üzerindeki işçi (API-Football ücretsiz paketi). ?live= ile test adresi verilebilir.
function liveBase() { return new URLSearchParams(location.search).get("live") || "https://futbol-lab-canli.burhan-r-unlu.workers.dev/"; }
const pair = (v, f = (x) => x) => (v ? `${v[0] == null ? "–" : f(v[0])} – ${v[1] == null ? "–" : f(v[1])}` : "–");
function ageText(m) { return m < 1 ? "1 dakikadan az önce" : `${m} dakika önce`; }
function liveCard(m) {
  const c = m.canlı;
  let h = `<div class="sel"><div class="h"><div><b>${esc(m.ev)} ${m.skor[0]} – ${m.skor[1]} ${esc(m.deplasman)}</b><br><span class="muted">${esc(m.ülke)} · ${esc(m.lig)}</span></div>
    <div style="text-align:right"><span class="tag">${esc(m.durum === "HT" ? "devre arası" : m.dakika + ". dk")}</span></div></div>
    <div class="muted">Skor ve olaylar ${ageText(m.veri_yaşı_dk)} alındı${m.veri_yaşı_dk > 20 ? ' · <span class="warn">güncel değil</span>' : ""}.</div>`;
  if (c) {
    const p = c["ev/beraberlik/deplasman"];
    h += `<div style="display:flex;gap:12px;margin:8px 0;flex-wrap:wrap"><div><span class="muted">Ev</span><div class="p">${pct(p[0], 0)}</div></div><div><span class="muted">Beraberlik</span><div class="p">${pct(p[1], 0)}</div></div>
      <div><span class="muted">Deplasman</span><div class="p">${pct(p[2], 0)}</div></div><div><span class="muted">Kalan sürede gol</span><div class="p">${pct(c.kalan_sürede_gol, 0)}</div></div></div>
      <div class="muted">Maç sonu en olası skorlar: ${c.en_olası_skorlar.map((x) => `${x.skor} (${pct(x.olasılık, 0)})`).join(", ")}</div>
      ${m.maç_öncesi_1x2 ? `<div class="muted">Maç öncesi beklenti: ev ${pct(m.maç_öncesi_1x2[0], 0)} · X ${pct(m.maç_öncesi_1x2[1], 0)} · dep ${pct(m.maç_öncesi_1x2[2], 0)}</div>` : ""}
      <details><summary>Gerekçeler</summary><ul>${c.gerekçe.map((x) => `<li>${esc(x)}</li>`).join("")}</ul><p class="muted">${esc(c.not)}</p></details>`;
  }
  const st = m.istatistik;
  if (st) h += `<details><summary>Maç istatistikleri (${ageText(st.yaş_dk)} alındı)</summary>${table(Object.entries(st).filter(([k]) => !["alındı", "yaş_dk"].includes(k)).map(([k, v]) => ({ ölçüt: k, ev: v[0] ?? "–", deplasman: v[1] ?? "–" })))}</details>`;
  h += `<div class="muted">Kart: sarı ${pair(m.sarı)}, kırmızı ${pair(m.kırmızı)} · Oyuncu değişikliği ${pair(m.değişiklik)}</div>`;
  const ev = (m.olaylar || []).filter((e) => e.tür !== "subst" || true);
  if (ev.length) h += `<details><summary>Olaylar (${ev.length})</summary><ul>${ev.map((e) => `<li>${esc(e.dk)}' ${esc(e.takım)} · ${esc(e.tür === "subst" ? "değişiklik" : e.tür === "Card" ? "kart" : e.tür === "Goal" ? "gol" : e.tür)} ${esc(e.ayrıntı)} ${esc(e.oyuncu)}</li>`).join("")}</ul></details>`;
  if (m.eksik_oyuncular && m.eksik_oyuncular.length) h += `<details><summary>Sakat / cezalı oyuncular (${m.eksik_oyuncular.length})</summary><ul>${m.eksik_oyuncular.map((x) => `<li>${esc(x.takım)}: ${esc(x.oyuncu)} — ${esc(x.neden)}</li>`).join("")}</ul><p class="muted">Bilgi amaçlıdır; olasılığa katılmaz (yaklaşan maçlar için kadro verisiyle doğrulanmış bir model henüz yok).</p></details>`;
  if (m.eksikler.length) h += `<div class="warn" style="font-size:13px;margin-top:6px">${m.eksikler.map(esc).join("<br>")}</div>`;
  return h + "</div>";
}

async function renderLive() {
  let h = "";
  try {
    const r = await fetch(liveBase() + "live", { cache: "no-store" });
    const d = await r.json();
    const ago = d.güncellendi ? Math.round((Date.parse(d.şimdi) - Date.parse(d.güncellendi)) / 60000) : null;
    h += `<p class="muted">Kaynak: ${esc(d.kaynak || "API-Football")}. Veriler ${d.aralık_dk ? `yaklaşık her ${d.aralık_dk} dakikada` : "maç saatlerinde"} otomatik alınır (ücretsiz paket: günde 100 sorgu; bugün kalan ${d.bütçe ? d.bütçe.kalan : "?"}).
      Bu yüzden ekran anlık değildir; her maçta verinin kaç dakika önce alındığı yazar.${ago != null ? ` Son yoklama: ${ageText(ago)}.` : ""}</p>`;
    if (d.anahtar !== "tanımlı") h += `<p class="bad"><b>Canlı veri henüz bağlı değil:</b> API anahtarı işçiye eklenmemiş.</p>`;
    const ms = d.matches || [];
    if (!ms.length) h += `<p>${esc(d.durum === "tamam" ? "İzlenen liglerde şu an devam eden maç yok." : d.durum || "İzlenen liglerde şu an devam eden maç yok.")}</p>`;
    else h += ms.slice().sort((a, b) => (b.bülten_eşleşmesi ? 1 : 0) - (a.bülten_eşleşmesi ? 1 : 0) || b.dakika - a.dakika).map(liveCard).join("");
  } catch (e) { h += `<p class="warn">Canlı veri sunucusuna ulaşılamadı (${esc(e.message)}). Bülten ve diğer bölümler etkilenmez.</p>`; }
  h += `<details><summary>Canlı model nasıl çalışıyor?</summary><ul>
    <li>Olasılıklar: maç öncesi gol beklentisi + skor + kırmızı kart + kalan süre. Bu model StatsBomb olay verisiyle dakika dakika yeniden oynatmada sade modelden iyi çıktı.</li>
    <li>Şut, gerçek xG, topa sahip olma ve son 5/10/15 dakika ivmesi gösterilir ama olasılığa katılmaz: yeniden oynatma testinde iyileştirme ayırt edilemedi.</li>
    <li>İzlenen ligler bültendeki 21 lig. Bültende eşleşmeyen maçta lig ortalaması kullanılır ve bu kartta yazar.</li>
    <li>Canlı tahminler 15/30/45/60/75/85. dakikalarda kaydedilir ve maç bitince Geçmiş Performans'ta ayrı değerlendirilir.</li></ul></details>`;
  $("liveStatus").innerHTML = h;
}

function summaryRows(o) {
  return Object.entries(o || {}).map(([k, v]) => ({ dönem: k.replaceAll("_", " "), n: v.n, "gerçekleşme": v.n ? pct(v.isabet) : "–", "ort. olasılık": v.n ? pct(v.ort_olasılık) : "–", Brier: v.brier ?? "–", "log-loss": v.log_loss ?? "–" }));
}

async function renderPerformance() {
  try {
    const p = await loadPerf();
    let h = `<p class="muted">Güncellendi: ${fmtStamp(p.güncellendi)}. ${esc(p.not)}</p>`;
    h += "<h3 style='font-size:15px'>Tekil tahminler</h3>" + table(summaryRows(p.tekil)) + `<p class="muted">Bekleyen (sonucu henüz yayımlanmamış): ${p.bekleyen_tekil ?? 0}</p>`;
    if (p.kalibrasyon) h += "<h3 style='font-size:15px'>Olasılık dilimlerine göre gerçekleşme</h3><p class='muted'>Model %70 dediğinde gerçekten yaklaşık %70 sıklıkta gerçekleşiyor mu?</p>" +
      table(p.kalibrasyon.map((c) => ({ dilim: c.dilim, n: c.n, "ort. olasılık": c.n ? pct(c.ort_olasılık) : "–", gerçekleşme: c.n ? pct(c.gerçekleşme) : "–" })));
    if (p.tekil_tür) h += "<h3 style='font-size:15px'>Sonuç türüne göre</h3>" + table(Object.entries(p.tekil_tür).map(([k, v]) => ({ tür: k, n: v.n, gerçekleşme: pct(v.isabet), "ort. olasılık": pct(v.ort_olasılık), Brier: v.brier })));
    if (p.tekil_lig) h += "<details><summary>Lige göre</summary>" + table(Object.entries(p.tekil_lig).map(([k, v]) => ({ lig: k, n: v.n, gerçekleşme: pct(v.isabet), "ort. olasılık": pct(v.ort_olasılık), Brier: v.brier }))) + "</details>";
    h += "<h3 style='font-size:15px'>Simülasyon kombinasyonları</h3>" + (p.kombinasyon && Object.keys(p.kombinasyon).length ?
      table(Object.entries(p.kombinasyon).map(([k, v]) => ({ kategori: k, n: v.n, tutan: v.n ? pct(v.isabet) : "–", "ort. birleşik olasılık": v.n ? pct(v.ort_olasılık) : "–", "ort. oran": v.ort_toplam_oran, "parasız birim sonuç": v.parasız_simülasyon_birim_getiri }))) : "<p class='muted'>Sonuçlanmış kombinasyon yok.</p>");
    h += "<h3 style='font-size:15px'>Skor tahminleri</h3>" + (p.skor && p.skor.n ? table([{ n: p.skor.n, "birinci skor isabeti": pct(p.skor.birinci_skor_isabeti), "birinci skor ort. olasılık": pct(p.skor.birinci_skor_ort_olasılık),
      "ilk üç kapsama": pct(p.skor.ilk_üç_kapsama), "ilk üç ort. olasılık": pct(p.skor.ilk_üç_ort_olasılık), "İY ilk üç kapsama": pct(p.skor.ilk_yarı_ilk_üç_kapsama) }]) : "<p class='muted'>Sonuçlanmış skor tahmini yok.</p>");
    const cl = p.canlı || {};
    h += "<h3 style='font-size:15px'>Canlı tahminler</h3>" + (cl.durum === "tamam" ?
      table([["tümü", cl.tüm], ...Object.entries(cl.kontrol_dakikası || {})].map(([k, v]) => ({ kontrol: k, n: v.n, "1X2 isabet": pct(v.isabet), RPS: v.RPS, Brier: v.Brier, "log-loss": v.log_loss, "skor ilk üç kapsama": pct(v.skor_ilk3_kapsama) }))) +
      `<p class="muted">${esc(cl.not)} Bekleyen: ${cl.bekleyen ?? 0}.</p>` : `<p class="muted">${esc(cl.not || "Canlı kayıt yok.")}</p>`);
    if (p.son_sonuçlananlar && p.son_sonuçlananlar.length) h += "<details><summary>Son sonuçlanan tekil tahminler</summary>" +
      table(p.son_sonuçlananlar.slice().reverse().map((r) => ({ saat: fmtTime(r.başlama), maç: `${r.ev} – ${r.deplasman}`, seçenek: r.seçenek, olasılık: pct(r.olasılık, 0), sonuç: r.y ? "tuttu" : "tutmadı" }))) + "</details>";
    $("pOut").innerHTML = h;
  } catch (e) { $("pOut").innerHTML = `<p class="warn">${esc(e.message)}</p>`; }
}

async function renderSettings() {
  let h = `<p>Bu sitede veri yükleme, maç seçme veya elle hesaplama gerekmez. Bülten, kombinasyonlar ve performans GitHub Actions'ta otomatik üretilir ve kaydedilir.</p>`;
  try {
    const b = await loadBulletin();
    h += table([{ ayar: "Son bülten", değer: `${fmtStamp(b.üretildi)} (${ageText(b.üretildi)})` }, { ayar: "Kod sürümü", değer: b.kod },
      { ayar: "Fikstür ve oran kaynağı", değer: `${b.kaynak.fikstür_ve_oranlar} · dosya güncellemesi ${fmtStamp(b.kaynak.fikstür_dosyası_güncelleme)}` },
      { ayar: "Canlı veri", değer: b.canlı.durum }, { ayar: "Değerlendirilen ligler", değer: Object.keys(b.ligler).length }]);
  } catch (e) { h += `<p class="warn">${esc(e.message)}</p>`; }
  $("setOut").innerHTML = h;
  $("rcLinks").innerHTML = [...document.querySelectorAll("#rcNav button")].map((b) => `<button data-go="${b.dataset.view}">${esc(b.textContent)}</button>`).join("");
  $("rcLinks").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { showView(b.dataset.go); history.replaceState(null, "", "#" + b.dataset.go); }));
}

// Canlı ekran açıkken 2 dakikada bir sessizce yenilenir (işçinin kendi yoklama aralığı 15–60 dk'dır).
setInterval(() => { const el = $("liveStatus"); if (el && el.offsetParent !== null) renderLive(); }, 120000);
