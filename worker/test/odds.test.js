import test from "node:test";
import assert from "node:assert/strict";
import { oddsTick, oddsRoute, normEvent, dailyCap, ODDS_SPORTS, ODDS_DAILY, ODDS_DAILY_MAX, ODDS_MONTHLY, ODDS_COST } from "../src/odds.js";

const kv = () => { const m = new Map(); return { get: async (k) => m.get(k) ?? null, put: async (k, v) => m.set(k, v), _m: m }; };
const resp = (status, body, rem = 400) => ({ status, ok: status < 300, json: async () => body,
  headers: { get: (h) => (h === "x-requests-remaining" ? String(rem) : h === "x-requests-last" ? "2" : null) } });
const T0 = new Date("2026-12-17T08:00:00Z");
const ev = (h, a, t = "2026-12-18T19:30:00Z") => ({ id: h + a, commence_time: t, home_team: h, away_team: a, bookmakers: [
  { key: "b1", markets: [{ key: "h2h", last_update: "2026-12-17T07:00:00Z", outcomes: [{ name: h, price: 1.5 }, { name: "Draw", price: 4.2 }, { name: a, price: 6.0 }] },
    { key: "totals", outcomes: [{ name: "Over", point: 2.5, price: 1.6 }, { name: "Under", point: 2.5, price: 2.3 }] }] },
  { key: "b2", markets: [{ key: "h2h", outcomes: [{ name: h, price: 1.6 }, { name: "Draw", price: 4.0 }, { name: a, price: 5.0 }] }] }] });

test("normEvent: şirket ortalaması; eksik pazar sayılmaz", () => {
  const n = normEvent(ev("Bayern Munich", "Werder Bremen"), "D1");
  assert.equal(n.AvgH, 1.55); assert.equal(n.AvgD, 4.1); assert.equal(n.AvgA, 5.5);
  assert.equal(n["Avg>2.5"], 1.6); assert.equal(n.şirket_1x2, 2); assert.equal(n.şirket_altüst, 1);
});

test("anahtar yoksa istek yok; /events ücretsiz, /odds yalnızca yakın maçı olan ligde ve günlük sınırda", async () => {
  let n = 0;
  assert.equal((await oddsTick({ KV: kv() }, T0, async () => { n++; })).durum, "anahtar yok"); assert.equal(n, 0);
  const env = { KV: kv(), ODDS_API_KEY: "k" };
  const calls = [];
  const f = async (url) => { calls.push(url);
    if (url.includes("/events")) return resp(200, url.includes("bundesliga?") || url.includes("soccer_germany_bundesliga/") ? [ev("Bayern Munich", "Werder Bremen")] : []);
    return resp(200, [ev("Bayern Munich", "Werder Bremen")]); };
  const keys = Object.keys(ODDS_SPORTS);
  for (let i = 0; i < Math.ceil(keys.length / 6); i++) await oddsTick(env, new Date(T0.getTime() + i * 300e3), f);
  const odds = calls.filter((u) => u.includes("/odds?"));
  assert.equal(odds.length, 1); assert.ok(odds[0].includes("soccer_germany_bundesliga/odds"));
  const r = await oddsRoute(env, T0);
  assert.equal(r.ligler.soccer_germany_bundesliga.maçlar[0].AvgH, 1.55);
  assert.equal(r.bütçe.bu_ay_harcanan, ODDS_COST);
  assert.ok(!JSON.stringify(r).includes('"k"')); // anahtar yanıtta yok
  calls.length = 0; await oddsTick(env, new Date(T0.getTime() + 3600e3), f);
  assert.equal(calls.filter((u) => u.includes("/odds?")).length, 0); // aynı gün ikinci kez alınmaz
});

test("günlük kredi sınırı aşılmaz; 401 kilitler", async () => {
  const env = { KV: kv(), ODDS_API_KEY: "k" };
  const st = { events_t: T0.getTime(), lig: Object.fromEntries(Object.keys(ODDS_SPORTS).map((s) => [s, { yakın: 3, ilk: "2026-12-18" }])) };
  await env.KV.put("odds:state", JSON.stringify(st));
  let n = 0;
  await oddsTick(env, T0, async () => { n++; return resp(200, []); });
  assert.equal(n, Math.floor(dailyCap(0, T0) / ODDS_COST));
  const env2 = { KV: kv(), ODDS_API_KEY: "k" };
  await oddsTick(env2, T0, async () => resp(401, {}));
  assert.ok(await env2.KV.get("odds:block"));
  n = 0; await oddsTick(env2, T0, async () => { n++; return resp(200, []); }); assert.equal(n, 0);
});

test("esnek günlük sınır: ay toplamı aşılmaz, en az/en çok sınırları", () => {
  assert.equal(dailyCap(0, new Date("2026-12-01T00:00:00Z")), ODDS_DAILY_MAX === 30 ? Math.max(ODDS_DAILY, Math.min(30, Math.floor(1.5 * 450 / 31))) : null);
  assert.equal(dailyCap(ODDS_MONTHLY, new Date("2026-12-20T00:00:00Z")), ODDS_DAILY); // tavan ayrıca ODDS_MONTHLY ile korunur
  assert.equal(dailyCap(0, new Date("2026-12-31T00:00:00Z")), ODDS_DAILY_MAX);
});

test("kapanış: açılıştan sonra, maça 3 saatten az kala aynı başlama için bir kez alınır; geçmişe yazılır", async () => {
  const env = { KV: kv(), ODDS_API_KEY: "k" };
  const t = "2026-12-18T19:30:00Z";
  const st = { events_t: Date.parse("2026-12-18T17:00:00Z"), lig: { soccer_germany_bundesliga: { yakın: 1, ilk: t, başlamalar: [t], oran_gün: "2026-12-18" } } };
  await env.KV.put("odds:state", JSON.stringify(st));
  let n = 0;
  const f = async () => { n++; return resp(200, [ev("Bayern Munich", "Werder Bremen", t)]); };
  await oddsTick(env, new Date("2026-12-18T15:00:00Z"), f); assert.equal(n, 0); // 4,5 saat var
  await oddsTick(env, new Date("2026-12-18T17:00:00Z"), f); assert.equal(n, 1);
  await oddsTick(env, new Date("2026-12-18T18:00:00Z"), f); assert.equal(n, 1); // aynı başlama için tekrar yok
  const h = JSON.parse(await env.KV.get("odds:hist:2026-12-18"));
  assert.equal(h.length, 1); assert.equal(h[0].tür, "kapanış"); assert.equal(h[0].maçlar[0].AvgH, 1.55);
});
