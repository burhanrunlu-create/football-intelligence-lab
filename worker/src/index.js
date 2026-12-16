// Futbol Analiz Laboratuvarı — canlı veri işçisi (Cloudflare Workers, ücretsiz paket).
// * Kaynak, wrangler.toml'daki LIVE_SOURCE ile seçilir (providers/). "paused" iken HİÇBİR dış veri sorgusu yapılmaz.
// * API anahtarları yalnızca Workers gizli değişkenlerinde durur; koda, depoya ve tarayıcıya yazılmaz.
// * Sonuçlar KV'de saklanır; site /live, günlük kayıt /log ile okunur. Kullanıcıdan veri istenmez.
import { predict } from "./model.js";
import { select } from "./providers/index.js";
import { collect, enabledResultSources, RESULT_PROVIDERS } from "./results.js";
import { fdTick, fdRoute } from "./fdorg.js";
import { oddsTick, oddsRoute, oddsHistRoute } from "./odds.js";

const BULLETIN = "https://raw.githubusercontent.com/burhanrunlu-create/football-intelligence-lab/prospective-log/bulletin/latest.json";
const PARAMS = "https://burhanrunlu-create.github.io/football-intelligence-lab/results/inplay_study.json";
export const DIVS = ["E0", "E1", "E2", "E3", "SC0", "SC1", "SC2", "SC3", "D1", "D2", "I1", "I2", "SP1", "SP2", "F1", "F2", "N1", "B1", "P1", "T1", "G1"];
const CHECKPOINTS = [15, 30, 45, 60, 75, 85];
const MATCH_WINDOW_MIN = 130;

const day = (d) => d.toISOString().slice(0, 10);
const J = (o) => JSON.stringify(o);
async function kvGet(env, k, def = null) { const v = await env.KV.get(k); return v ? JSON.parse(v) : def; }
async function kvPut(env, k, v, ttlDays = 10) { await env.KV.put(k, J(v), { expirationTtl: ttlDays * 86400 }); }

// ---- Sorgu bütçesi (sağlayıcıdan bağımsız) ----
async function budget(env, now, prov) {
  return kvGet(env, `budget:${prov ? prov.ad : "-"}:${day(now)}`, { used: 0, remaining: prov ? prov.günlük_sınır : 0, calls: [] });
}
function makeCtx(env, now, prov, b) {
  return { env, now, async request(url, headers, remainingOf) {
    if (b.remaining - 1 < prov.yedek) throw new Error("bütçe");
    const r = await fetch(url, { headers });
    const rem = remainingOf ? remainingOf(r) : NaN;
    b.used += 1;
    b.remaining = Number.isFinite(rem) ? rem : b.remaining - 1;
    b.calls.push([now.toISOString().slice(11, 16), new URL(url).pathname]);
    await kvPut(env, `budget:${prov.ad}:${day(now)}`, b, 3);
    if (r.status === 401 || r.status === 403 || r.status === 429) {
      // Yetki/sınır hatasında kaynak kendini kilitler: 401/403 elle açılana kadar, 429 ertesi güne kadar tekrar denenmez.
      await kvPut(env, "block:" + prov.ad, { t: now.toISOString(), durum: r.status, kalıcı: r.status !== 429 }, r.status === 429 ? 1 : 365);
      throw new Error(`kaynak ${r.status}`);
    }
    return r.json();
  } };
}

// ---- Takım adı eşleştirme ----
const ALIAS = { man: "manchester", utd: "united", "nott'm": "nottingham", nottm: "nottingham", spurs: "tottenham", wolves: "wolverhampton",
  sp: "sporting", ath: "athletic", "m'gladbach": "monchengladbach", gladbach: "monchengladbach", ein: "eintracht", fc: "", cf: "", afc: "", sc: "",
  ac: "", as: "", ss: "", us: "", sv: "", fk: "", sk: "", club: "", de: "", the: "", cd: "", ud: "", rc: "", rcd: "", ca: "", vfb: "", vfl: "", tsg: "", "1.": "" };
export function norm(name) {
  return (name || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9' ]/g, " ")
    .split(/\s+/).map((t) => (t in ALIAS ? ALIAS[t] : t)).filter((t) => t.length > 1);
}
export function sim(a, b) {
  const A = norm(a), B = norm(b);
  if (!A.length || !B.length) return 0;
  let hit = 0;
  for (const x of A) if (B.some((y) => y === x || (x.length >= 4 && y.startsWith(x)) || (y.length >= 4 && x.startsWith(y)))) hit++;
  return hit / Math.max(A.length, B.length);
}
export function matchBulletin(m, bulletinMatches) {
  if (!m.div) return null;
  const date = new Date(m.ts * 1000);
  let best = null, bs = 0;
  for (const b of bulletinMatches || []) {
    if (!b.match_id.startsWith(m.div + "-") || !b.λ) continue;
    if (Math.abs(new Date(b.başlama.slice(0, 10)) - new Date(day(date))) > 86400000) continue;
    const s = sim(m.ev.ad, b.ev) + sim(m.dep.ad, b.deplasman);
    if (s > bs) { bs = s; best = b; }
  }
  return bs >= 0.9 ? best : null;
}

const pct = (x) => `%${Math.round(100 * x)}`;
export function analyse(m, bm, params, stats, polledAt, nowMs) {
  const count = (tür, side) => m.olaylar.filter((e) => e.tür === tür && e.taraf === side).length;
  const red = [count("kırmızı", 0), count("kırmızı", 1)];
  const lam = bm ? bm.λ : null;
  const out = { id: m.id, lig: m.lig, ülke: m.ülke, kod: m.div, ev: m.ev.ad, deplasman: m.dep.ad, durum: m.durum, dakika: m.dakika, uzatma: m.uzatma, skor: m.skor,
    kırmızı: red, sarı: [count("kart", 0), count("kart", 1)], değişiklik: [count("değişiklik", 0), count("değişiklik", 1)],
    olaylar: m.olaylar.map((e) => ({ dk: e.dk, takım: e.taraf === 0 ? m.ev.ad : m.dep.ad, tür: e.tür, ayrıntı: e.ayrıntı, oyuncu: e.oyuncu })),
    veri_alındı: polledAt, veri_yaşı_dk: Math.round((nowMs - Date.parse(polledAt)) / 60000),
    bülten_eşleşmesi: bm ? `${bm.ev} – ${bm.deplasman}` : null, maç_öncesi_1x2: bm ? bm.maç_öncesi_1x2 : null, maç_öncesi_λ: lam, istatistik: null, eksikler: [] };
  if (stats) out.istatistik = { alındı: stats.t, yaş_dk: Math.round((nowMs - Date.parse(stats.t)) / 60000), ...stats.data };
  else out.eksikler.push("Maç istatistikleri (şut, xG, topa sahip olma, korner) bu maç için alınmadı: sorgu sınırı nedeniyle yalnızca sırayla seçilen maçlarda alınır.");
  if (m.dakika_tahmini) out.eksikler.push("Kaynak dakika bilgisi vermiyor; dakika başlama saatinden tahmin edildi (devre arası ~15 dk varsayımı).");
  if (!bm) out.eksikler.push("Bu maç bültende eşleşmedi; maç öncesi beklenti yerine lig ortalaması (ev 1,45 / dep 1,15 gol) kullanıldı. Olasılıklar daha belirsizdir.");
  if (["oynanıyor", "devre arası"].includes(m.durum) && params) {
    const L = lam || [1.45, 1.15];
    const t = m.durum === "devre arası" ? 45 : m.dakika;
    const r = predict(params, L[0], L[1], t, m.skor, red);
    const pre = bm && bm.maç_öncesi_1x2;
    const why = [lam ? `Maç öncesi gol beklentisi: ${m.ev.ad} ${lam[0]}, ${m.dep.ad} ${lam[1]}.` : "Maç öncesi beklenti yok (lig ortalaması kullanıldı).",
      `${t}. dakika, skor ${m.skor[0]}-${m.skor[1]}; kalan sürede beklenen gol: ev ${r.kalan_gol_beklentisi[0].toFixed(2)}, dep ${r.kalan_gol_beklentisi[1].toFixed(2)}.`];
    if (pre) {
      const names = ["ev sahibi", "beraberlik", "deplasman"];
      const d = r.p.map((x, i) => x - pre[i]);
      const k = d.map(Math.abs).indexOf(Math.max(...d.map(Math.abs)));
      why.push(`En büyük değişim: ${names[k]} ${pct(pre[k])} → ${pct(r.p[k])} (${m.skor[0] === m.skor[1] ? "skor eşit; kalan süre azaldıkça beraberlik olasılığı artar" : "skordaki fark ve kalan süre"}).`);
    }
    if (red[0] + red[1]) why.push(`Kırmızı kart: ev ${red[0]}, dep ${red[1]} (tarihsel veride eksik kalan takımın gol hızı yaklaşık %40 düşer, rakibinki %67 artar).`);
    out.canlı = { "ev/beraberlik/deplasman": r.p.map((x) => +x.toFixed(4)), maç_öncesi: pre || null,
      en_olası_skorlar: r.skor_ilk3.map((x) => ({ skor: x.skor, olasılık: +x.olasılık.toFixed(3) })), skor_dağılımı: r.skor_dağılımı.map((x) => ({ skor: x.skor, olasılık: +x.olasılık.toFixed(3) })),
      kalan_sürede_gol: +r.kalan_sürede_gol.toFixed(3), sonraki_gol: r.sonraki_gol.map((x) => +x.toFixed(3)), kalan_gol_beklentisi: r.kalan_gol_beklentisi.map((x) => +x.toFixed(2)),
      model: "canlı model (maç öncesi λ + skor + kırmızı kart + kalan süre)", gerekçe: why,
      not: "Şut, xG ve topa sahip olma gösterilir ama olasılığa katılmaz: yeniden oynatma testinde canlı olasılığı iyileştirmedi." };
  }
  return out;
}

async function refreshStatic(env) {
  let meta = await kvGet(env, "static", { t: 0 });
  if (Date.now() - meta.t > 3 * 3600e3) {
    try {
      const [b, p] = await Promise.all([fetch(BULLETIN).then((r) => r.json()), fetch(PARAMS).then((r) => r.json())]);
      meta = { t: Date.now(), maçlar: b.maçlar, bülten: b.üretildi, params: p["canlı_model"]["çarpanlar"] };
      await kvPut(env, "static", meta, 3);
    } catch (e) { meta.hata = String(e); }
  }
  return meta;
}

export async function tick(env, now = new Date()) {
  const sel = select(env);
  if (sel.durum !== "etkin") {
    // Duraklatılmış / hazır olmayan kaynak: dış sorgu YOK; yalnızca durum yazılır. KV ücretsiz pakette günde 1000 yazma sınırı
    // olduğundan durum değişmedikçe en fazla saatte bir yazılır ("güncellendi" = durumun son doğrulandığı an).
    const prev = await kvGet(env, "live");
    if (!prev || prev.durum !== sel.durum || prev.neden !== sel.neden || now - Date.parse(prev.güncellendi || 0) >= 60 * 60e3)
      await kvPut(env, "live", { matches: [], durum: sel.durum, neden: sel.neden, güncellendi: now.toISOString() });
    return { t: now.toISOString(), adımlar: [sel.durum] };
  }
  const prov = sel.sağlayıcı;
  const blk = await kvGet(env, "block:" + prov.ad);
  if (blk) {
    await kvPut(env, "live", { matches: [], durum: "kaynak kilitli", neden: `Kaynak ${blk.t} tarihinde ${blk.durum} hatası verdi; ${blk.kalıcı ? "elle açılana kadar" : "ertesi güne kadar"} sorgu yapılmıyor.`, güncellendi: now.toISOString() });
    return { t: now.toISOString(), adımlar: ["kaynak kilitli"] };
  }
  const b = await budget(env, now, prov);
  const ctx = makeCtx(env, now, prov, b);
  const d = day(now);
  const log = { t: now.toISOString(), kaynak: prov.ad, adımlar: [] };
  let fixtures = await kvGet(env, "fixtures:" + d);
  if (!fixtures) {
    fixtures = (await prov.günün_maçları(ctx, d)).map((m) => ({ id: m.id, ts: m.ts, div: m.div }));
    await kvPut(env, "fixtures:" + d, fixtures);
    log.adımlar.push(`fikstür ${fixtures.length}`);
  }
  const yd = day(new Date(now.getTime() - 86400e3));
  if (!(await env.KV.get("results:" + yd)) && now.getUTCHours() >= 4) {
    const res = {};
    for (const m of await prov.günün_maçları(ctx, yd)) if (m.durum === "bitti") res[m.id] = m.skor;
    await kvPut(env, "results:" + yd, res, 30);
    log.adımlar.push(`dün sonuç ${Object.keys(res).length}`);
  }
  if (prov.sakatlıklar && !(await env.KV.get("injuries:" + d)) && fixtures.length) {
    try { await kvPut(env, "injuries:" + d, await prov.sakatlıklar(ctx, d)); } catch (e) { await kvPut(env, "injuries:" + d, { _hata: String(e) }); }
  }
  const nowS = now.getTime() / 1000;
  const playing = fixtures.filter((f) => nowS >= f.ts - 300 && nowS <= f.ts + MATCH_WINDOW_MIN * 60);
  const live = await kvGet(env, "live", { matches: [], polled_at: null });
  const usable = b.remaining - prov.yedek;
  const interval = usable > 40 ? 15 : usable > 20 ? 30 : 60;
  const since = live.polled_at ? (now - Date.parse(live.polled_at)) / 60000 : 1e9;
  if (!playing.length) {
    await kvPut(env, "live", { ...live, matches: [], durum: "izlenen liglerde oynanan maç yok", güncellendi: now.toISOString() });
    log.adımlar.push("canlı maç yok");
  } else if (since >= interval - 1 && usable > 0) {
    const st = await refreshStatic(env);
    const r = await prov.canlı(ctx, [...new Set(playing.map((f) => f.div))]);
    const polled = now.toISOString();
    const statsAll = await kvGet(env, "stats", {});
    if (prov.istatistik) {
      let statBudget = Math.max(0, Math.min(2, b.remaining - prov.yedek - Math.ceil(120 / interval)));
      for (const m of r.slice().sort((a, c) => (statsAll[a.id]?.t || "").localeCompare(statsAll[c.id]?.t || ""))) {
        if (statBudget <= 0) break;
        try { statsAll[m.id] = { t: polled, data: await prov.istatistik(ctx, m) }; statBudget--; } catch { break; }
      }
    }
    for (const k of Object.keys(statsAll)) if (!r.some((x) => x.id === k)) delete statsAll[k];
    await kvPut(env, "stats", statsAll, 1);
    const inj = await kvGet(env, "injuries:" + d, {});
    const matches = r.map((m) => ({ ...analyse(m, matchBulletin(m, st.maçlar), st.params, statsAll[m.id], polled, now.getTime()), eksik_oyuncular: inj[m.id] || [] }));
    const lg = await kvGet(env, "log:" + d, {});
    for (const m of matches) {
      if (!m.canlı) continue;
      for (const c of CHECKPOINTS) {
        const key = `${m.id}@${c}`;
        if (m.dakika >= c && m.dakika < c + 15 && !lg[key]) lg[key] = { id: m.id, kontrol: c, dakika: m.dakika, skor: m.skor, kırmızı: m.kırmızı, p: m.canlı["ev/beraberlik/deplasman"],
          skor_ilk3: m.canlı.en_olası_skorlar, eşleşti: !!m.bülten_eşleşmesi, ev: m.ev, deplasman: m.deplasman, lig: m.lig, kaynak: prov.ad, kaydedildi: polled };
      }
    }
    await kvPut(env, "log:" + d, lg, 60);
    await kvPut(env, "live", { matches, polled_at: polled, güncellendi: polled, bülten: st.bülten, aralık_dk: interval, durum: "tamam" });
    log.adımlar.push(`canlı ${matches.length}`);
  } else log.adımlar.push(`bekle (${Math.round(since)}/${interval} dk)`);
  await kvPut(env, "lastrun", { ...log, bütçe: { kullanılan: b.used, kalan: b.remaining } }, 2);
  return log;
}

// ---- Kesinleşmiş sonuçlar (canlı kaynaktan bağımsız; saatte bir, bugün ve dün) ----
export async function resultsTick(env, now = new Date(), force = false) {
  const srcs = enabledResultSources(env);
  if (!srcs.length) return { adım: "sonuç kaynağı yok" };
  const last = await kvGet(env, "results_meta", { t: 0 });
  if (!force && now.getTime() - last.t < 55 * 60e3) return { adım: "bekle" };
  const blocked = {};
  for (const a of srcs) { const b = await kvGet(env, "rblock:" + a); if (b) blocked[a] = b; }
  const get = async (url, headers) => {
    const r = await fetch(url, { headers: { "user-agent": "futbol-lab-arastirma/1.0", ...headers } });
    if (!r.ok) {
      const ad = Object.keys(RESULT_PROVIDERS).find((k) => url.includes(k === "football-data.org" ? "football-data.org" : k));
      if ((r.status === 401 || r.status === 403) && ad) await kvPut(env, "rblock:" + ad, { t: now.toISOString(), durum: r.status }, 365);
      const e = new Error(`HTTP ${r.status}`); e.status = r.status; throw e;
    }
    return r.json();
  };
  const out = {};
  for (const off of [0, 1]) {
    const d = day(new Date(now.getTime() - off * 86400e3));
    const res = await collect(env, d, get, sim, blocked);
    await kvPut(env, "fres:" + d, { ...res, güncellendi: now.toISOString() }, 120);
    out[d] = res.kaynak_durumu;
  }
  await kvPut(env, "results_meta", { t: now.getTime(), durum: out }, 3);
  return out;
}

const CORS = { "access-control-allow-origin": "*", "content-type": "application/json; charset=utf-8", "cache-control": "no-store" };

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(tick(env).catch(async (e) => kvPut(env, "lasterror", { t: new Date().toISOString(), e: String(e) }, 3)));
    ctx.waitUntil(fdTick(env).catch(async (e) => kvPut(env, "fd:error", { t: new Date().toISOString(), e: String(e) }, 3)));
    ctx.waitUntil(oddsTick(env).catch(async (e) => kvPut(env, "odds:error", { t: new Date().toISOString(), e: String(e) }, 3)));
    ctx.waitUntil(resultsTick(env).catch(async (e) => kvPut(env, "results_error", { t: new Date().toISOString(), e: String(e) }, 3)));
  },
  async fetch(req, env) {
    const u = new URL(req.url);
    const now = new Date();
    if (u.pathname === "/live") {
      const sel = select(env);
      const live = await kvGet(env, "live", { matches: [], durum: "henüz veri yok" });
      const prov = sel.sağlayıcı;
      const b = prov ? await budget(env, now, prov) : null;
      return new Response(J({ ...live, şimdi: now.toISOString(), kaynak_durumu: sel.durum, kaynak_nedeni: sel.neden || null,
        kaynak: prov ? prov.etiket : "yok (duraklatıldı)", bütçe: b ? { günlük: prov.günlük_sınır, kullanılan: b.used, kalan: b.remaining, ayrılan_pay: prov.yedek } : null,
        son_çalışma: await kvGet(env, "lastrun"), son_hata: await kvGet(env, "lasterror") }), { headers: CORS });
    }
    if (u.pathname === "/log") {
      const days = Math.min(60, Number(u.searchParams.get("days") || 14));
      const out = {};
      for (let i = 0; i <= days; i++) {
        const d = day(new Date(now.getTime() - i * 86400e3));
        const [lg, rs] = await Promise.all([kvGet(env, "log:" + d), kvGet(env, "results:" + d)]);
        if (lg || rs) out[d] = { kayıtlar: lg || {}, sonuçlar: rs || {} };
      }
      return new Response(J(out), { headers: CORS });
    }
    if (u.pathname === "/results") {
      const days = Math.min(30, Number(u.searchParams.get("days") || 3));
      const out = { şimdi: now.toISOString(), etkin_kaynaklar: enabledResultSources(env), son_toplama: await kvGet(env, "results_meta"), günler: {} };
      for (let i = 0; i <= days; i++) {
        const d = day(new Date(now.getTime() - i * 86400e3));
        const r = await kvGet(env, "fres:" + d);
        if (r) out.günler[d] = r;
      }
      return new Response(J(out), { headers: CORS });
    }
    if (u.pathname === "/odds/history") {
      return new Response(J(await oddsHistRoute(env, u, now)), { headers: { ...CORS, "cache-control": "public, max-age=300" } });
    }
    if (u.pathname === "/odds") {
      return new Response(J(await oddsRoute(env, now)), { headers: { ...CORS, "cache-control": "public, max-age=120" } });
    }
    if (u.pathname.startsWith("/fd/")) {
      const r = await fdRoute(u, env, now);
      if (r) return new Response(J(r), { headers: { ...CORS, "cache-control": "public, max-age=120" } });
    }
    return new Response(J({ ad: "futbol-lab-canli", uçlar: ["/live", "/log?days=14", "/results?days=3", "/fd/status", "/fd/matches", "/fd/standings", "/fd/season?comp=CL", "/odds", "/odds/history?days=3"] }), { headers: CORS });
  },
};
