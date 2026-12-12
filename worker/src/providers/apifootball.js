// Sağlayıcı: API-Football v3 (ücretsiz paket). Ham yanıtları ortak biçime çevirir; çekirdek bu biçimden başka bir şey bilmez.
// Ortak maç biçimi: { id, ts, div, lig, ülke, ev:{id,ad}, dep:{id,ad}, durum, dakika, uzatma, skor:[e,d],
//                     olaylar:[{dk, taraf:0|1, tür:"gol"|"kart"|"kırmızı"|"değişiklik"|"diğer", ayrıntı, oyuncu}] }
const BASE = "https://v3.football.api-sports.io/";
export const LEAGUES = { 39: "E0", 40: "E1", 41: "E2", 42: "E3", 179: "SC0", 180: "SC1", 183: "SC2", 184: "SC3", 78: "D1", 79: "D2",
  135: "I1", 136: "I2", 140: "SP1", 141: "SP2", 61: "F1", 62: "F2", 88: "N1", 144: "B1", 94: "P1", 203: "T1", 197: "G1" };
const DIV2ID = Object.fromEntries(Object.entries(LEAGUES).map(([k, v]) => [v, k]));
const LIVE = ["1H", "HT", "2H", "ET", "BT", "P", "LIVE", "INT", "SUSP"];

async function api(ctx, path) {
  const r = await ctx.request(BASE + path, { "x-apisports-key": ctx.env.APISPORTS_KEY }, (res) => Number(res.headers.get("x-ratelimit-requests-remaining")));
  if (r.errors && Object.keys(r.errors).length) throw new Error("API-Football: " + JSON.stringify(r.errors));
  return r.response;
}

export function normMatch(x) {
  const H = x.teams.home.id;
  const kind = (e) => e.type === "Goal" ? (/Missed/i.test(e.detail) ? "diğer" : "gol") : e.type === "Card" ? (/Red|Second Yellow/i.test(e.detail) ? "kırmızı" : "kart") : e.type === "subst" ? "değişiklik" : "diğer";
  return { id: String(x.fixture.id), ts: x.fixture.timestamp, div: LEAGUES[x.league.id] || null, lig: x.league.name, ülke: x.league.country,
    ev: { id: H, ad: x.teams.home.name }, dep: { id: x.teams.away.id, ad: x.teams.away.name },
    durum: LIVE.includes(x.fixture.status.short) ? (x.fixture.status.short === "HT" ? "devre arası" : "oynanıyor") : x.fixture.status.short === "FT" ? "bitti" : "başlamadı",
    dakika: x.fixture.status.elapsed || 0, uzatma: x.fixture.status.extra || null, skor: [x.goals.home || 0, x.goals.away || 0],
    olaylar: (x.events || []).map((e) => ({ dk: e.time.elapsed + (e.time.extra ? "+" + e.time.extra : ""), taraf: e.team && e.team.id === H ? 0 : 1, tür: kind(e), ayrıntı: e.detail, oyuncu: e.player ? e.player.name : "" })) };
}

export default {
  ad: "api-football", etiket: "API-Football ücretsiz paket (v3.football.api-sports.io)", günlük_sınır: 100, yedek: 8,
  hazır: (env) => (env.APISPORTS_KEY ? { ok: true } : { ok: false, neden: "API anahtarı (APISPORTS_KEY) tanımlı değil" }),
  async günün_maçları(ctx, date) { return (await api(ctx, `fixtures?date=${date}`)).filter((x) => LEAGUES[x.league.id]).map(normMatch); },
  async sakatlıklar(ctx, date) {
    const out = {};
    for (const x of await api(ctx, `injuries?date=${date}`)) if (LEAGUES[x.league.id]) (out[x.fixture.id] ||= []).push({ takım: x.team.name, oyuncu: x.player.name, tür: x.player.type, neden: x.player.reason });
    return out;
  },
  async canlı(ctx, divs) { return (await api(ctx, `fixtures?live=${divs.map((d) => DIV2ID[d]).filter(Boolean).join("-")}`)).filter((x) => LEAGUES[x.league.id]).map(normMatch); },
  async istatistik(ctx, m) {
    const o = {};
    for (const t of await api(ctx, `fixtures/statistics?fixture=${m.id}`)) o[t.team.id] = Object.fromEntries(t.statistics.map((s) => [s.type, s.value]));
    const H = o[m.ev.id] || {}, A = o[m.dep.id] || {};
    const p = (k) => [H[k] ?? null, A[k] ?? null];
    return { "gerçek xG": p("expected_goals"), şut: p("Total Shots"), "isabetli şut": p("Shots on Goal"), "topa sahip olma": p("Ball Possession"), korner: p("Corner Kicks"), faul: p("Fouls") };
  },
};
