import test from "node:test";
import assert from "node:assert/strict";
import { duePlan, fdTick, fdRoute, normMatch, FD_MAX_PER_TICK, FD_COMPS } from "../src/fdorg.js";

const kv = () => { const m = new Map(); return { get: async (k) => m.get(k) ?? null, put: async (k, v) => m.set(k, v), _m: m }; };
const resp = (status, body, left = 9) => ({ status, ok: status < 300, json: async () => body, headers: { get: (h) => (h === "X-Requests-Available-Minute" ? String(left) : null) } });

test("plan: maç listesi önce, tick başına en fazla FD_MAX_PER_TICK istek", async () => {
  const jobs = duePlan({}, Date.now());
  assert.equal(jobs[0].tür, "maçlar");
  assert.equal(jobs.length, 1 + 2 * FD_COMPS.length);
  const env = { KV: kv(), FOOTBALL_DATA_ORG_KEY: "x" };
  let n = 0;
  const r = await fdTick(env, new Date(), async (url) => { n++; return resp(200, url.includes("standings") ? { standings: [] } : { matches: [] }); });
  assert.equal(n, FD_MAX_PER_TICK); assert.equal(r.durum, "tamam");
  n = 0; await fdTick(env, new Date(Date.now() + 60e3), async () => { n++; return resp(200, { matches: [], standings: [] }); });
  assert.equal(n, FD_MAX_PER_TICK); // kalan işler
});

test("anahtar yoksa istek yok; 401 kaynağı kilitler; yarışma 403'ü yalnızca o işi erteler", async () => {
  let n = 0;
  assert.equal((await fdTick({ KV: kv() }, new Date(), async () => { n++; })).durum, "anahtar yok"); assert.equal(n, 0);
  const env = { KV: kv(), FOOTBALL_DATA_ORG_KEY: "x" };
  await fdTick(env, new Date(), async (url) => (url.includes("/matches?") ? resp(200, { matches: [] }) : resp(403, {})));
  assert.equal(await env.KV.get("fdblock"), null);
  const env2 = { KV: kv(), FOOTBALL_DATA_ORG_KEY: "x" };
  await fdTick(env2, new Date(), async () => resp(401, {}));
  assert.ok(await env2.KV.get("fdblock"));
  n = 0; await fdTick(env2, new Date(), async () => { n++; return resp(200, {}); }); assert.equal(n, 0);
});

test("dakikalık hak azalınca durur; uçlar yalnızca önbellekten okur ve anahtarı göstermez", async () => {
  const env = { KV: kv(), FOOTBALL_DATA_ORG_KEY: "gizli-anahtar" };
  let n = 0;
  await fdTick(env, new Date(), async () => { n++; return resp(200, { matches: [{ id: 1, competition: { code: "CL", name: "UEFA Champions League" }, utcDate: "2026-12-15T20:00:00Z", status: "FINISHED",
    homeTeam: { shortName: "A" }, awayTeam: { shortName: "B" }, score: { fullTime: { home: 2, away: 1 }, halfTime: { home: 1, away: 0 } } }] }, 1); });
  assert.equal(n, 1);
  const out = await fdRoute(new URL("https://x/fd/matches"), env, new Date());
  assert.equal(out.maçlar[0].div, "CL"); assert.deepEqual(out.maçlar[0].ms, [2, 1]); assert.deepEqual(out.maçlar[0].iy, [1, 0]);
  const st = await fdRoute(new URL("https://x/fd/status"), env, new Date());
  assert.ok(!JSON.stringify(st).includes("gizli-anahtar") && !JSON.stringify(out).includes("gizli-anahtar"));
});

test("normMatch durumları", () => {
  assert.equal(normMatch({ status: "TIMED", score: {} }).durum, "başlamadı");
  assert.equal(normMatch({ status: "POSTPONED", score: {} }).durum, "ertelendi");
});

test("fdTick: vadesi gelmiş iş yoksa KV'ye hiç yazmaz (günlük 1000 yazma sınırı)", async () => {
  const env = { KV: kv(), FOOTBALL_DATA_ORG_KEY: "x" }; const t0 = Date.parse("2026-12-15T07:00:00Z");
  const ok = async (url) => resp(200, url.includes("standings") ? { standings: [] } : { matches: [] });
  for (let i = 0; i < 4; i++) await fdTick(env, new Date(t0 + i * 60e3), ok); // bütün işler bitsin
  let puts = 0; const put = env.KV.put; env.KV.put = async (k, v, o) => { puts++; return put(k, v, o); };
  const r = await fdTick(env, new Date(t0 + 10 * 60e3), ok);
  assert.equal(r.durum, "iş yok"); assert.equal(puts, 0);
});
