import test from "node:test";
import assert from "node:assert";
import { readFileSync } from "node:fs";
import { predict } from "../src/model.js";
import { matchBulletin, sim, analyse, tick } from "../src/index.js";
import { normMatch } from "../src/providers/apifootball.js";

const params = JSON.parse(readFileSync(new URL("../../research/results/inplay_study.json", import.meta.url)))["canlı_model"]["çarpanlar"];

test("olasılıklar toplamı 1, skor ve kart etkisi yönü doğru", () => {
  const a = predict(params, 1.5, 1.1, 60, [1, 0], [0, 0]);
  assert.ok(Math.abs(a.p.reduce((x, y) => x + y) - 1) < 1e-9);
  const b = predict(params, 1.5, 1.1, 60, [1, 0], [1, 0]);
  assert.ok(b.p[0] < a.p[0], "ev kırmızı görünce ev galibiyeti düşmeli");
  const c = predict(params, 1.5, 1.1, 90, [2, 1]);
  assert.ok(c.p[0] > 0.95);
});

test("Python ile birebir aynı (parite)", () => {
  const ref = JSON.parse(readFileSync(new URL("./parity.json", import.meta.url)));
  for (const r of ref) {
    const p = predict(params, r.lh, r.la, r.t, r.score, r.red).p;
    p.forEach((x, i) => assert.ok(Math.abs(x - r.p[i]) < 1e-9, JSON.stringify(r)));
  }
});

test("takım adı eşleştirme", () => {
  assert.ok(sim("Manchester United", "Man United") >= 0.45);
  const bm = [{ match_id: "E0-2026-12-13-Man United-Wolves", ev: "Man United", deplasman: "Wolves", başlama: "2026-12-13T15:00", λ: [1.6, 0.9] },
    { match_id: "E0-2026-12-13-Arsenal-Chelsea", ev: "Arsenal", deplasman: "Chelsea", başlama: "2026-12-13T15:00", λ: [1.4, 1.2] }];
  const m = normMatch({ league: { id: 39 }, fixture: { id: 5, timestamp: Date.parse("2026-12-13T15:00:00Z") / 1000, status: { short: "NS" } }, goals: {},
    teams: { home: { id: 1, name: "Manchester United" }, away: { id: 2, name: "Wolverhampton Wanderers" } } });
  assert.strictEqual(matchBulletin(m, bm).ev, "Man United");
  m.div = "SP1";
  assert.strictEqual(matchBulletin(m, bm), null);
});

function fakeEnv(extra = {}) {
  const m = new Map();
  return { KV: { get: async (k) => m.get(k) ?? null, put: async (k, v) => m.set(k, v) }, _m: m, ...extra };
}

test("duraklatılmış kaynak: hiçbir dış sorgu yapılmaz", async () => {
  let n = 0;
  globalThis.fetch = async () => { n++; throw new Error("dış sorgu yapılmamalıydı"); };
  for (const env of [fakeEnv(), fakeEnv({ LIVE_SOURCE: "paused", APISPORTS_KEY: "x" }), fakeEnv({ LIVE_SOURCE: "api-football" })]) {
    const r = await tick(env, new Date("2026-12-13T15:30:00Z"));
    assert.ok(["duraklatıldı", "hazır değil"].includes(r.adımlar[0]));
    assert.match(JSON.parse(env._m.get("live")).durum, /duraklatıldı|hazır değil/);
  }
  assert.strictEqual(n, 0);
});

test("bütçe: etkin kaynakta canlı maç yokken yalnızca günlük sorgular, ayrılan pay korunur", async () => {
  const env = fakeEnv({ LIVE_SOURCE: "api-football", APISPORTS_KEY: "x" });
  const calls = [];
  globalThis.fetch = async (url) => {
    calls.push(String(url));
    return new Response(JSON.stringify({ errors: [], response: [] }), { headers: { "x-ratelimit-requests-remaining": String(100 - calls.length) } });
  };
  await tick(env, new Date("2026-12-13T10:00:00Z"));
  await tick(env, new Date("2026-12-13T10:05:00Z"));
  assert.ok(calls.length <= 3, calls.join());
  env._m.set("budget:api-football:2026-12-13", JSON.stringify({ used: 92, remaining: 8, calls: [] }));
  env._m.delete("fixtures:2026-12-13");
  const before = calls.length;
  await assert.rejects(tick(env, new Date("2026-12-13T10:10:00Z")));
  assert.strictEqual(calls.length, before);
});

test("kaynak 403 verirse hata fırlatılır (askıya alınmış hesapta yeniden denemez)", async () => {
  const env = fakeEnv({ LIVE_SOURCE: "api-football", APISPORTS_KEY: "x" });
  let n = 0;
  globalThis.fetch = async () => { n++; return new Response("{}", { status: 403 }); };
  await assert.rejects(tick(env, new Date("2026-12-13T10:00:00Z")), /403/);
  const r = await tick(env, new Date("2026-12-13T10:05:00Z"));
  assert.strictEqual(n, 1);
  assert.strictEqual(r.adımlar[0], "kaynak kilitli");
});

test("analiz: devam eden maçta canlı olasılık, sonraki gol ve eksik veri notu", () => {
  const m = normMatch({ fixture: { id: 1, timestamp: 0, status: { short: "2H", elapsed: 70 } }, league: { id: 39, name: "Premier League", country: "England" },
    teams: { home: { id: 10, name: "A" }, away: { id: 20, name: "B" } }, goals: { home: 0, away: 1 },
    events: [{ time: { elapsed: 30 }, team: { id: 10 }, type: "Card", detail: "Red Card", player: { name: "x" } }] });
  const a = analyse(m, null, params, null, "2026-12-13T15:00:00Z", Date.parse("2026-12-13T15:06:00Z"));
  assert.strictEqual(a.veri_yaşı_dk, 6);
  assert.deepStrictEqual(a.kırmızı, [1, 0]);
  assert.ok(a.canlı["ev/beraberlik/deplasman"][2] > 0.6);
  const ng = a.canlı.sonraki_gol;
  assert.ok(Math.abs(ng[0] + ng[1] + ng[2] - 1) < 1e-3 && ng[2] > ng[0]);
  assert.strictEqual(a.eksikler.length, 2);
});

test("OpenLigaDB aday sağlayıcı: ortak biçime çeviri (dakika tahmini işaretli)", async () => {
  const { normMatch: olNorm } = await import("../src/providers/openligadb.js");
  const x = { matchID: 9, matchDateTimeUTC: "2026-12-13T14:30:00Z", leagueName: "1. Fußball-Bundesliga 2026/2027", matchIsFinished: false,
    team1: { teamId: 1, teamName: "FC Bayern München" }, team2: { teamId: 2, teamName: "Borussia Dortmund" },
    goals: [{ matchMinute: 12, scoreTeam1: 1, scoreTeam2: 0, goalGetterName: "A" }, { matchMinute: 40, scoreTeam1: 1, scoreTeam2: 1, goalGetterName: "B", isPenalty: true }] };
  const m = olNorm(x, "bl1", Date.parse("2026-12-13T15:50:00Z"));
  assert.strictEqual(m.div, "D1");
  assert.deepStrictEqual(m.skor, [1, 1]);
  assert.strictEqual(m.durum, "oynanıyor");
  assert.ok(m.dakika_tahmini && m.dakika === 65);
  assert.deepStrictEqual(m.olaylar.map((e) => e.taraf), [0, 1]);
  const a = analyse(m, null, params, null, "2026-12-13T15:50:00Z", Date.parse("2026-12-13T15:50:00Z"));
  assert.ok(a.canlı);
});

// ---- sonuç katmanı ----
import { merge, collect } from "../src/results.js";
import { sim as simFn } from "../src/index.js";
test("sonuç birleştirme: aynı maç eşleşir, çelişki işaretlenir, bitmemiş maç alınmaz", () => {
  const a = { kaynak: "A", alındı: "t", maçlar: [{ div: "D1", başlama: "2026-12-12T14:30:00Z", ev: "Borussia Dortmund", deplasman: "FC Augsburg", durum: "bitti", ms: [2, 0], iy: [1, 0] },
    { div: "D1", başlama: "2026-12-12T17:30:00Z", ev: "Werder Bremen", deplasman: "Bayer Leverkusen", durum: "oynanıyor", ms: [0, 0] }] };
  const b = { kaynak: "B", alındı: "t", maçlar: [{ div: "D1", başlama: "2026-12-12T14:30:00Z", ev: "Dortmund", deplasman: "Augsburg", durum: "bitti", ms: [2, 1], iy: [1, 0] }] };
  const m = merge([a, b], simFn);
  assert.equal(m.length, 1);
  assert.equal(m[0].kaynaklar.length, 2);
  assert.equal(m[0].çelişki, true);
});
test("sonuç kaynağı yoksa veya anahtar yoksa dış sorgu yapılmaz", async () => {
  let calls = 0;
  const get = async () => { calls++; return {}; };
  const r1 = await collect({ RESULT_SOURCES: "" }, "2026-12-12", get, simFn);
  const r2 = await collect({ RESULT_SOURCES: "football-data.org" }, "2026-12-12", get, simFn);
  assert.equal(calls, 0);
  assert.match(r2.kaynak_durumu["football-data.org"], /hazır değil/);
  assert.equal(r1.maçlar.length, 0);
});
test("football-data.org normalizasyonu ve 403 kilidi", async () => {
  const get = async (url, h) => { assert.equal(h["X-Auth-Token"], "proxy-injected"); return { matches: [{ competition: { code: "PL", name: "Premier League" }, utcDate: "2026-12-12T15:00:00Z", status: "FINISHED",
    homeTeam: { name: "Arsenal FC", shortName: "Arsenal" }, awayTeam: { name: "Chelsea FC", shortName: "Chelsea" }, score: { fullTime: { home: 1, away: 1 }, halfTime: { home: 0, away: 1 } }, id: 1 }] }; };
  const r = await collect({ RESULT_SOURCES: "football-data.org", FOOTBALL_DATA_ORG_KEY: "proxy-injected" }, "2026-12-12", get, simFn);
  assert.deepEqual(r.maçlar[0].ms, [1, 1]); assert.equal(r.maçlar[0].div, "E0");
  const r3 = await collect({ RESULT_SOURCES: "football-data.org", FOOTBALL_DATA_ORG_KEY: "x" }, "2026-12-12", async () => { const e = new Error("HTTP 403"); e.status = 403; throw e; }, simFn);
  assert.match(r3.kaynak_durumu["football-data.org"], /kilitlendi/);
});
test("TheSportsDB normalizasyonu: yalnızca bitmiş ve skoru olan maç sonuç sayılır", async () => {
  const get = async () => ({ events: [
    { strLeague: "Turkish Super Lig", strTimestamp: "2026-12-12T16:00:00", dateEvent: "2026-12-12", strHomeTeam: "Galatasaray", strAwayTeam: "Rizespor", strStatus: "Match Finished", intHomeScore: "3", intAwayScore: "1", idEvent: "1" },
    { strLeague: "Turkish Super Lig", strTimestamp: "2026-12-12T19:00:00", dateEvent: "2026-12-12", strHomeTeam: "Samsunspor", strAwayTeam: "Alanyaspor", strStatus: "2H", intHomeScore: "1", intAwayScore: "0", idEvent: "2" },
    { strLeague: "Unknown League", strTimestamp: "2026-12-12T12:00:00+00:00", dateEvent: "2026-12-12", strHomeTeam: "A", strAwayTeam: "B", strStatus: "FT", intHomeScore: null, intAwayScore: null, idEvent: "3" }] });
  const r = await collect({ RESULT_SOURCES: "thesportsdb" }, "2026-12-12", get, simFn);
  assert.equal(r.maçlar.length, 1);
  assert.equal(r.maçlar[0].div, "T1"); assert.deepEqual(r.maçlar[0].ms, [3, 1]); assert.equal(r.maçlar[0].başlama, "2026-12-12T16:00:00Z");
});
