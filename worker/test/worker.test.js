import test from "node:test";
import assert from "node:assert";
import { readFileSync } from "node:fs";
import { predict } from "../src/model.js";
import { matchBulletin, sim, analyse, tick } from "../src/index.js";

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
  assert.ok(sim("Manchester United", "Man United") >= 0.9 / 2);
  const bm = [{ match_id: "E0-2026-12-13-Man United-Wolves", ev: "Man United", deplasman: "Wolves", başlama: "2026-12-13T15:00", λ: [1.6, 0.9] },
    { match_id: "E0-2026-12-13-Arsenal-Chelsea", ev: "Arsenal", deplasman: "Chelsea", başlama: "2026-12-13T15:00", λ: [1.4, 1.2] }];
  const fx = { league: { id: 39 }, fixture: { date: "2026-12-13T15:00:00+00:00" }, teams: { home: { name: "Manchester United" }, away: { name: "Wolverhampton Wanderers" } } };
  assert.strictEqual(matchBulletin(fx, bm).ev, "Man United");
  fx.league.id = 140;
  assert.strictEqual(matchBulletin(fx, bm), null);
});

function fakeEnv() {
  const m = new Map();
  return { APISPORTS_KEY: "x", KV: { get: async (k) => m.get(k) ?? null, put: async (k, v) => m.set(k, v) }, _m: m };
}

test("bütçe: canlı maç yokken sadece günlük sorgular, ayrılan pay korunur", async () => {
  const env = fakeEnv();
  const calls = [];
  globalThis.fetch = async (url) => {
    calls.push(String(url));
    const body = String(url).includes("fixtures?date") ? [] : [];
    return new Response(JSON.stringify({ errors: [], response: body }), { headers: { "x-ratelimit-requests-remaining": String(100 - calls.length) } });
  };
  await tick(env, new Date("2026-12-13T10:00:00Z"));
  await tick(env, new Date("2026-12-13T10:05:00Z"));
  assert.ok(calls.length <= 3, calls.join());
  // bütçe ayrılan payın altına düşerse sorgu yapılmaz
  env._m.set("budget:2026-12-13", JSON.stringify({ used: 92, remaining: 8, calls: [] }));
  env._m.delete("fixtures:2026-12-13");
  const before = calls.length;
  await assert.rejects(tick(env, new Date("2026-12-13T10:10:00Z")));
  assert.strictEqual(calls.length, before);
});

test("analiz: devam eden maçta canlı olasılık ve eksik veri notu", () => {
  const fx = { fixture: { id: 1, status: { short: "2H", elapsed: 70 } }, league: { id: 39, name: "Premier League", country: "England" },
    teams: { home: { id: 10, name: "A" }, away: { id: 20, name: "B" } }, goals: { home: 0, away: 1 },
    events: [{ time: { elapsed: 30 }, team: { id: 10 }, type: "Card", detail: "Red Card", player: { name: "x" } }] };
  const a = analyse(fx, null, params, null, "2026-12-13T15:00:00Z", Date.parse("2026-12-13T15:06:00Z"));
  assert.strictEqual(a.veri_yaşı_dk, 6);
  assert.deepStrictEqual(a.kırmızı, [1, 0]);
  assert.ok(a.canlı["ev/beraberlik/deplasman"][2] > 0.6);
  assert.strictEqual(a.eksikler.length, 2);
});
