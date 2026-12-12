// Futbol Analiz Laboratuvarı — canlı veri işçisi (Cloudflare Workers, ücretsiz paket).
// * Her 5 dakikada zamanlanmış çalışır; API-Football'a yalnızca izlenen liglerde maç varken ve sorgu bütçesi elverdiğinde gider.
// * API anahtarı yalnızca Workers gizli değişkeninde (APISPORTS_KEY) durur; koda ve depoya yazılmaz.
// * Sonuçlar KV'de saklanır; site /live, günlük kayıt /log ile okunur. Kullanıcıdan veri istenmez.
import { predict } from "./model.js";

const API = "https://v3.football.api-sports.io/";
const BULLETIN = "https://raw.githubusercontent.com/burhanrunlu-create/football-intelligence-lab/prospective-log/bulletin/latest.json";
const PARAMS = "https://burhanrunlu-create.github.io/football-intelligence-lab/results/inplay_study.json";
// API-Football lig kimliği → football-data.co.uk lig kodu (bültenle aynı 21 lig)
export const LEAGUES = { 39: "E0", 40: "E1", 41: "E2", 42: "E3", 179: "SC0", 180: "SC1", 183: "SC2", 184: "SC3", 78: "D1", 79: "D2",
  135: "I1", 136: "I2", 140: "SP1", 141: "SP2", 61: "F1", 62: "F2", 88: "N1", 144: "B1", 94: "P1", 203: "T1", 197: "G1" };
const DAILY_LIMIT = 100, RESERVE = 8;          // ücretsiz paket: günde 100 sorgu; acil durum payı
const CHECKPOINTS = [15, 30, 45, 60, 75, 85]; // canlı tahminlerin kaydedildiği dakikalar
const MATCH_WINDOW_MIN = 130;                  // başlama + 130 dk içinde maç "devam ediyor olabilir" sayılır

const day = (d) => d.toISOString().slice(0, 10);
const J = (o) => JSON.stringify(o);

async function kvGet(env, k, def = null) { const v = await env.KV.get(k); return v ? JSON.parse(v) : def; }
async function kvPut(env, k, v, ttlDays = 10) { await env.KV.put(k, J(v), { expirationTtl: ttlDays * 86400 }); }

// ---- Sorgu bütçesi ----
async function budget(env, now) {
  const b = await kvGet(env, "budget:" + day(now), { used: 0, remaining: DAILY_LIMIT, calls: [] });
  return b;
}
async function api(env, now, path, b) {
  if (b.remaining - 1 < RESERVE && !path.startsWith("status")) throw new Error("bütçe");
  const r = await fetch(API + path, { headers: { "x-apisports-key": env.APISPORTS_KEY } });
  const rem = Number(r.headers.get("x-ratelimit-requests-remaining"));
  b.used += 1;
  if (Number.isFinite(rem)) b.remaining = rem; else b.remaining -= 1;
  b.calls.push([now.toISOString().slice(11, 16), path.split("?")[0]]);
  await kvPut(env, "budget:" + day(now), b, 3);
  const d = await r.json();
  if (d.errors && Object.keys(d.errors).length) throw new Error("API: " + J(d.errors));
  return d.response;
}

// ---- Takım adı eşleştirme (API-Football ↔ football-data) ----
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
export function matchBulletin(fx, bulletinMatches) {
  const div = LEAGUES[fx.league.id];
  const date = fx.fixture.date.slice(0, 10);
  let best = null, bs = 0;
  for (const m of bulletinMatches || []) {
    if (!m.match_id.startsWith(div + "-") || !m.λ) continue;
    if (Math.abs(new Date(m.başlama.slice(0, 10)) - new Date(date)) > 86400000) continue;
    const s = sim(fx.teams.home.name, m.ev) + sim(fx.teams.away.name, m.deplasman);
    if (s > bs) { bs = s; best = m; }
  }
  return bs >= 0.9 ? best : null;
}

// ---- Çıktı ----
function stateOf(fx) {
  const ev = fx.events || [];
  const red = [0, 0], yellow = [0, 0], subs = [0, 0];
  const H = fx.teams.home.id;
  for (const e of ev) {
    const side = e.team && e.team.id === H ? 0 : 1;
    if (e.type === "Card" && /Red|Second Yellow/i.test(e.detail)) red[side]++;
    else if (e.type === "Card") yellow[side]++;
    if (e.type === "subst") subs[side]++;
  }
  return { red, yellow, subs };
}

function statsOf(resp) {
  const out = {};
  for (const t of resp || []) {
    const o = {};
    for (const s of t.statistics) o[s.type] = s.value;
    out[t.team.id] = o;
  }
  return out;
}

export function analyse(fx, bm, params, stats, polledAt, nowMs) {
  const t = fx.fixture.status.elapsed || 0;
  const score = [fx.goals.home || 0, fx.goals.away || 0];
  const s = stateOf(fx);
  const lam = bm ? bm.λ : null;
  const out = {
    id: fx.fixture.id, lig: fx.league.name, ülke: fx.league.country, kod: LEAGUES[fx.league.id], ev: fx.teams.home.name, deplasman: fx.teams.away.name,
    durum: fx.fixture.status.short, dakika: t, uzatma: fx.fixture.status.extra, skor: score, kırmızı: s.red, sarı: s.yellow, değişiklik: s.subs,
    olaylar: (fx.events || []).map((e) => ({ dk: e.time.elapsed + (e.time.extra ? "+" + e.time.extra : ""), takım: e.team ? e.team.name : "", tür: e.type, ayrıntı: e.detail, oyuncu: e.player ? e.player.name : "" })),
    veri_alındı: polledAt, veri_yaşı_dk: Math.round((nowMs - Date.parse(polledAt)) / 60000),
    bülten_eşleşmesi: bm ? `${bm.ev} – ${bm.deplasman}` : null, maç_öncesi_1x2: bm ? bm.maç_öncesi_1x2 : null, maç_öncesi_λ: lam,
    istatistik: null, eksikler: [],
  };
  if (stats) {
    const H = stats.data[fx.teams.home.id] || {}, A = stats.data[fx.teams.away.id] || {};
    const pick = (k) => [H[k] ?? null, A[k] ?? null];
    out.istatistik = { alındı: stats.t, yaş_dk: Math.round((nowMs - Date.parse(stats.t)) / 60000), "gerçek xG": pick("expected_goals"), şut: pick("Total Shots"),
      "isabetli şut": pick("Shots on Goal"), "topa sahip olma": pick("Ball Possession"), korner: pick("Corner Kicks"), faul: pick("Fouls") };
  } else out.eksikler.push("Maç istatistikleri (şut, xG, topa sahip olma, korner) bu maç için henüz alınmadı: günlük 100 sorgu sınırı nedeniyle yalnızca sırayla seçilen maçlarda alınır.");
  if (!bm) out.eksikler.push("Bu maç bültende eşleşmedi; maç öncesi beklenti yerine lig ortalaması (ev 1,45 / dep 1,15 gol) kullanıldı. Olasılıklar daha belirsizdir.");
  if (["HT", "1H", "2H", "ET", "BT", "P", "LIVE", "INT", "SUSP"].includes(fx.fixture.status.short) && params) {
    const L = lam || [1.45, 1.15];
    const t_eff = fx.fixture.status.short === "HT" ? 45 : t;
    const r = predict(params, L[0], L[1], t_eff, score, s.red);
    out.canlı = { "ev/beraberlik/deplasman": r.p.map((x) => +x.toFixed(4)), en_olası_skorlar: r.skor_ilk3.map((x) => ({ skor: x.skor, olasılık: +x.olasılık.toFixed(3) })),
      kalan_sürede_gol: +r.kalan_sürede_gol.toFixed(3), kalan_gol_beklentisi: r.kalan_gol_beklentisi.map((x) => +x.toFixed(2)), model: "canlı model (maç öncesi λ + skor + kırmızı kart + kalan süre)",
      gerekçe: [
        lam ? `Maç öncesi gol beklentisi: ${fx.teams.home.name} ${lam[0]}, ${fx.teams.away.name} ${lam[1]}.` : "Maç öncesi beklenti yok (lig ortalaması).",
        `${t_eff}. dakika, skor ${score[0]}-${score[1]}; kalan sürede beklenen gol: ev ${r.kalan_gol_beklentisi[0].toFixed(2)}, dep ${r.kalan_gol_beklentisi[1].toFixed(2)}.`,
        s.red[0] + s.red[1] ? `Kırmızı kart: ev ${s.red[0]}, dep ${s.red[1]} (eksik kalan takımın gol hızı yaklaşık %40 düşer, rakibinki %67 artar — tarihsel veri).` : "Kırmızı kart yok.",
      ],
      not: "Şut, xG ve topa sahip olma gösterilir ama olasılığa katılmaz: yeniden oynatma testinde canlı olasılığı iyileştirmedi." };
  }
  return out;
}

async function refreshStatic(env, now) {
  let meta = await kvGet(env, "static", { t: 0 });
  if (Date.now() - meta.t > 3 * 3600e3) {
    try {
      const [b, p] = await Promise.all([fetch(BULLETIN, { cf: { cacheTtl: 600 } }).then((r) => r.json()), fetch(PARAMS).then((r) => r.json())]);
      meta = { t: Date.now(), maçlar: b.maçlar, bülten: b.üretildi, params: p["canlı_model"]["çarpanlar"] };
      await kvPut(env, "static", meta, 3);
    } catch (e) { meta.hata = String(e); }
  }
  return meta;
}

export async function tick(env, now = new Date()) {
  if (!env.APISPORTS_KEY) {
    await kvPut(env, "live", { matches: [], durum: "API anahtarı tanımlı değil (Cloudflare panelinde APISPORTS_KEY gizli değişkeni eklenmeli)", güncellendi: now.toISOString() });
    return { t: now.toISOString(), adımlar: ["anahtar yok"] };
  }
  const b = await budget(env, now);
  const d = day(now);
  const log = { t: now.toISOString(), adımlar: [] };
  // 1) Günün fikstürü (günde 1 sorgu) ve dünün sonuçları (günde 1 sorgu, kayıtları değerlendirmek için)
  let fixtures = await kvGet(env, "fixtures:" + d);
  if (!fixtures) {
    const r = await api(env, now, `fixtures?date=${d}`, b);
    fixtures = r.filter((x) => LEAGUES[x.league.id]).map((x) => ({ id: x.fixture.id, ts: x.fixture.timestamp, lig: x.league.id, ev: x.teams.home.name, dep: x.teams.away.name }));
    await kvPut(env, "fixtures:" + d, fixtures);
    log.adımlar.push(`fikstür ${fixtures.length}`);
  }
  const yd = day(new Date(now.getTime() - 86400e3));
  if (!(await env.KV.get("results:" + yd)) && now.getUTCHours() >= 4) {
    const r = await api(env, now, `fixtures?date=${yd}`, b);
    const res = {};
    for (const x of r) if (LEAGUES[x.league.id] && x.fixture.status.short === "FT") res[x.fixture.id] = [x.goals.home, x.goals.away];
    await kvPut(env, "results:" + yd, res, 30);
    log.adımlar.push(`dün sonuç ${Object.keys(res).length}`);
  }
  // 2) Sakatlık/ceza listesi (günde 1 sorgu; izlenen ligler)
  if (!(await env.KV.get("injuries:" + d)) && fixtures.length) {
    try {
      const r = await api(env, now, `injuries?date=${d}`, b);
      const inj = {};
      for (const x of r) if (LEAGUES[x.league.id]) (inj[x.fixture.id] ||= []).push({ takım: x.team.name, oyuncu: x.player.name, tür: x.player.type, neden: x.player.reason });
      await kvPut(env, "injuries:" + d, inj);
      log.adımlar.push(`sakatlık ${Object.keys(inj).length} maç`);
    } catch (e) { await kvPut(env, "injuries:" + d, { _hata: String(e) }); }
  }
  // 3) Canlı sorgu: yalnızca izlenen bir maç oynanıyor olabilirken ve aralık dolduğunda
  const nowS = now.getTime() / 1000;
  const playing = fixtures.filter((f) => nowS >= f.ts - 300 && nowS <= f.ts + MATCH_WINDOW_MIN * 60);
  const live = await kvGet(env, "live", { matches: [], polled_at: null });
  const usable = b.remaining - RESERVE;
  const interval = usable > 40 ? 15 : usable > 20 ? 30 : 60; // dakika: bütçe azaldıkça seyrekleşir
  const since = live.polled_at ? (now - Date.parse(live.polled_at)) / 60000 : 1e9;
  if (!playing.length) {
    if (live.matches.length) await kvPut(env, "live", { ...live, matches: [], durum: "izlenen liglerde oynanan maç yok", güncellendi: now.toISOString() });
    log.adımlar.push("canlı maç yok");
  } else if (since >= interval - 1 && usable > 0) {
    const st = await refreshStatic(env, now);
    const ids = [...new Set(playing.map((f) => f.lig))].join("-");
    const r = await api(env, now, `fixtures?live=${ids}`, b);
    const polled = now.toISOString();
    // 4) İstatistik: kalan bütçeyle, en eski istatistikli canlı maçlardan en fazla 2 tanesi
    const statsAll = await kvGet(env, "stats", {});
    const futurePolls = Math.ceil(playing.length ? 120 / interval : 0);
    let statBudget = Math.max(0, Math.min(2, b.remaining - RESERVE - futurePolls));
    const order = r.slice().sort((a, c) => (statsAll[a.fixture.id]?.t || "").localeCompare(statsAll[c.fixture.id]?.t || ""));
    for (const fx of order) {
      if (statBudget <= 0) break;
      try { statsAll[fx.fixture.id] = { t: now.toISOString(), data: statsOf(await api(env, now, `fixtures/statistics?fixture=${fx.fixture.id}`, b)) }; statBudget--; } catch { break; }
    }
    for (const k of Object.keys(statsAll)) if (!r.some((x) => String(x.fixture.id) === k)) delete statsAll[k];
    await kvPut(env, "stats", statsAll, 1);
    const inj = await kvGet(env, "injuries:" + d, {});
    const matches = r.map((fx) => {
      const a = analyse(fx, matchBulletin(fx, st.maçlar), st.params, statsAll[fx.fixture.id], polled, now.getTime());
      a.eksik_oyuncular = inj[fx.fixture.id] || [];
      return a;
    });
    // 5) Kayıt: her maç için kontrol dakikalarındaki ilk canlı tahmin (sonradan değişmez)
    const lg = await kvGet(env, "log:" + d, {});
    for (const m of matches) {
      if (!m.canlı) continue;
      for (const c of CHECKPOINTS) {
        const key = `${m.id}@${c}`;
        if (m.dakika >= c && m.dakika < c + 15 && !lg[key]) lg[key] = { id: m.id, kontrol: c, dakika: m.dakika, skor: m.skor, kırmızı: m.kırmızı, p: m.canlı["ev/beraberlik/deplasman"],
          skor_ilk3: m.canlı.en_olası_skorlar, eşleşti: !!m.bülten_eşleşmesi, ev: m.ev, deplasman: m.deplasman, lig: m.lig, kaydedildi: polled };
      }
    }
    await kvPut(env, "log:" + d, lg, 60);
    await kvPut(env, "live", { matches, polled_at: polled, güncellendi: polled, bülten: st.bülten, aralık_dk: interval, durum: "tamam" });
    log.adımlar.push(`canlı ${matches.length}`);
  } else log.adımlar.push(`bekle (${Math.round(since)}/${interval} dk)`);
  await kvPut(env, "lastrun", { ...log, bütçe: { kullanılan: b.used, kalan: b.remaining } }, 2);
  return log;
}

const CORS = { "access-control-allow-origin": "*", "content-type": "application/json; charset=utf-8", "cache-control": "no-store" };

export default {
  async scheduled(event, env, ctx) { ctx.waitUntil(tick(env).catch(async (e) => kvPut(env, "lasterror", { t: new Date().toISOString(), e: String(e) }, 3))); },
  async fetch(req, env) {
    const u = new URL(req.url);
    const now = new Date();
    if (u.pathname === "/live") {
      const live = await kvGet(env, "live", { matches: [], durum: "henüz veri yok" });
      const b = await budget(env, now);
      return new Response(J({ ...live, şimdi: now.toISOString(), bütçe: { günlük: DAILY_LIMIT, kullanılan: b.used, kalan: b.remaining, ayrılan_pay: RESERVE },
        anahtar: env.APISPORTS_KEY ? "tanımlı" : "TANIMLI DEĞİL", son_çalışma: await kvGet(env, "lastrun"), son_hata: await kvGet(env, "lasterror"),
        kaynak: "API-Football ücretsiz paket (v3.football.api-sports.io)" }), { headers: CORS });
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
    return new Response(J({ ad: "futbol-lab-canli", uçlar: ["/live", "/log?days=14"] }), { headers: CORS });
  },
};
