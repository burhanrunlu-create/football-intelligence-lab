// football-data.org v4 — ücretsiz paket (kayıt + anahtar). Anahtar yalnızca Cloudflare gizli değişkeni FOOTBALL_DATA_ORG_KEY'de durur;
// tarayıcıya, depoya veya yanıtlara asla yazılmaz.
// * Sorgu sınırı: ücretsiz pakette dakikada 10 istek. İşçi 5 dakikada bir çalışır ve her çalışmada en fazla FD_MAX_PER_TICK istek yapar
//   (5 dakikada 6 istek ≈ dakikada 1,2). Yanıt başlığı X-Requests-Available-Minute 2'nin altına düşerse o çalışma durur.
// * Dışarıya açık uçlar (/fd/...) yalnızca önbellekten (KV) okur: ziyaretçi sayısı ne olursa olsun football-data.org'a ek istek gitmez.
// * 401/403: kaynak kilitlenir (fdblock), elle açılana kadar istek yapılmaz. 429: 15 dakika bekler.
// * Her kayıt kaynağı ve alınma zamanıyla saklanır; güncelliği /fd/status gösterir.

export const FD_BASE = "https://api.football-data.org/v4";
export const FD_COMPS = ["PL", "ELC", "BL1", "SA", "PD", "FL1", "DED", "PPL", "CL"];
// football-data.co.uk lig kodları (sistemin ana kimliği). CL bir lig değil: div "CL".
export const FD_DIV = { PL: "E0", ELC: "E1", BL1: "D1", SA: "I1", PD: "SP1", FL1: "F1", DED: "N1", PPL: "P1", CL: "CL" };
export const FD_MAX_PER_TICK = 6;
const EVERY = { maçlar: 30 * 60e3, puan: 6 * 3600e3, sezon: 12 * 3600e3 };

const iso = (d) => d.toISOString().slice(0, 10);
const durum = (s) => (s === "FINISHED" ? "bitti" : s === "IN_PLAY" || s === "PAUSED" ? "oynanıyor" : s === "POSTPONED" ? "ertelendi"
  : s === "CANCELLED" ? "iptal" : s === "SUSPENDED" ? "durduruldu" : "başlamadı");

export function normMatch(m) {
  const sc = m.score || {};
  return {
    id: m.id, comp: m.competition?.code, div: FD_DIV[m.competition?.code] || null, lig: m.competition?.name,
    aşama: m.stage || null, tur: m.matchday ?? null, grup: m.group || null,
    başlama: m.utcDate, durum: durum(m.status), ham_durum: m.status,
    ev: m.homeTeam?.shortName || m.homeTeam?.name, deplasman: m.awayTeam?.shortName || m.awayTeam?.name,
    ev_tam: m.homeTeam?.name, deplasman_tam: m.awayTeam?.name, ev_id: m.homeTeam?.id, deplasman_id: m.awayTeam?.id,
    ms: sc.fullTime?.home == null ? null : [sc.fullTime.home, sc.fullTime.away],
    iy: sc.halfTime?.home == null ? null : [sc.halfTime.home, sc.halfTime.away],
    süre: sc.duration || null, güncellendi_kaynak: m.lastUpdated || null,
  };
}

export function normStandings(r) {
  const t = (r.standings || []).find((s) => s.type === "TOTAL") || (r.standings || [])[0];
  const groups = (r.standings || []).filter((s) => s.type === "TOTAL");
  return {
    comp: r.competition?.code, div: FD_DIV[r.competition?.code] || null, lig: r.competition?.name,
    sezon: r.season?.startDate ? Number(r.season.startDate.slice(0, 4)) : null, tur: r.season?.currentMatchday ?? null,
    tablolar: (groups.length ? groups : t ? [t] : []).map((g) => ({
      aşama: g.stage || null, grup: g.group || null,
      sıra: (g.table || []).map((x) => ({ sıra: x.position, takım: x.team?.shortName || x.team?.name, takım_tam: x.team?.name, id: x.team?.id,
        o: x.playedGames, g: x.won, b: x.draw, m: x.lost, a: x.goalsFor, y: x.goalsAgainst, p: x.points, form: x.form || null })),
    })),
  };
}

async function kvGet(env, k, d = null) { const v = await env.KV.get(k); return v ? JSON.parse(v) : d; }
async function kvPut(env, k, v, days = 30) { await env.KV.put(k, JSON.stringify(v), { expirationTtl: days * 86400 }); }

// Hangi işler vadesi gelmiş? Sıra: maç listesi (fikstür + sonuç) her zaman önce; sonra en eski puan durumu / sezon maçları.
export function duePlan(plan, now) {
  const jobs = [];
  if (now - (plan.maçlar || 0) >= EVERY.maçlar) jobs.push({ tür: "maçlar", t: plan.maçlar || 0 });
  for (const c of FD_COMPS) {
    if (now - (plan["puan:" + c] || 0) >= EVERY.puan) jobs.push({ tür: "puan", comp: c, t: plan["puan:" + c] || 0 });
    if (now - (plan["sezon:" + c] || 0) >= EVERY.sezon) jobs.push({ tür: "sezon", comp: c, t: plan["sezon:" + c] || 0 });
  }
  return jobs.sort((a, b) => (a.tür === "maçlar" ? -1 : b.tür === "maçlar" ? 1 : a.t - b.t));
}

export async function fdTick(env, nowDate = new Date(), fetchImpl = fetch) {
  if (!env.FOOTBALL_DATA_ORG_KEY) return { durum: "anahtar yok" };
  const block = await kvGet(env, "fdblock");
  if (block) return { durum: "kilitli", ...block };
  const now = nowDate.getTime();
  const plan = await kvGet(env, "fd:plan", {});
  if (plan.bekle && now < plan.bekle) return { durum: "429 sonrası bekleme" };
  const due = duePlan(plan, now);
  // KV ücretsiz pakette günde 1000 yazma: yapılacak iş yoksa hiçbir şey yazılmaz.
  if (!due.length) return { durum: "iş yok" };
  const usageKey = "fd:usage:" + iso(nowDate);
  const usage = await kvGet(env, usageKey, { istek: 0, hata: 0 });
  const done = [];
  for (const job of due.slice(0, FD_MAX_PER_TICK)) {
    let url;
    if (job.tür === "maçlar") {
      const from = iso(new Date(now - 3 * 86400e3)), to = iso(new Date(now + 6 * 86400e3)); // en fazla 10 gün
      url = `${FD_BASE}/matches?dateFrom=${from}&dateTo=${to}`;
    } else if (job.tür === "puan") url = `${FD_BASE}/competitions/${job.comp}/standings`;
    else url = `${FD_BASE}/competitions/${job.comp}/matches`;
    const r = await fetchImpl(url, { headers: { "X-Auth-Token": env.FOOTBALL_DATA_ORG_KEY, "user-agent": "futbol-lab-arastirma/1.0" } });
    usage.istek++;
    const left = Number(r.headers.get("X-Requests-Available-Minute"));
    if (r.status === 401 || r.status === 403) {
      // 403 tek bir yarışma için "pakete dahil değil" de olabilir: yalnızca o işi uzun süre ertele; maç listesi 403 verirse kaynağı kilitle.
      if (job.tür === "maçlar" || r.status === 401) {
        await kvPut(env, "fdblock", { t: nowDate.toISOString(), durum: r.status, url: url.replace(FD_BASE, "") }, 365);
        usage.hata++; break;
      }
      plan[(job.tür === "puan" ? "puan:" : "sezon:") + job.comp] = now + 7 * 86400e3;
      done.push(`${job.tür} ${job.comp || ""}: ${r.status} (pakette yok)`); usage.hata++; continue;
    }
    if (r.status === 429) { plan.bekle = now + 15 * 60e3; usage.hata++; done.push("429"); break; }
    if (!r.ok) { usage.hata++; done.push(`${job.tür} ${job.comp || ""}: HTTP ${r.status}`); continue; }
    const body = await r.json();
    const stamp = nowDate.toISOString();
    if (job.tür === "maçlar") {
      await kvPut(env, "fd:matches", { alındı: stamp, aralık: url.split("?")[1], maçlar: (body.matches || []).map(normMatch) }, 14);
      plan.maçlar = now;
    } else if (job.tür === "puan") {
      await kvPut(env, "fd:standings:" + job.comp, { alındı: stamp, ...normStandings(body) }, 30);
      plan["puan:" + job.comp] = now;
    } else {
      await kvPut(env, "fd:season:" + job.comp, { alındı: stamp, comp: job.comp, div: FD_DIV[job.comp], sezon: body.filters?.season ?? null,
        maçlar: (body.matches || []).map(normMatch) }, 30);
      plan["sezon:" + job.comp] = now;
    }
    done.push(`${job.tür} ${job.comp || ""}`.trim());
    if (Number.isFinite(left) && left < 2) break;
  }
  plan.son = nowDate.toISOString();
  await kvPut(env, "fd:plan", plan, 60);
  await kvPut(env, usageKey, usage, 7);
  await kvPut(env, "fd:lastrun", { t: nowDate.toISOString(), işler: done, günlük_istek: usage.istek }, 3);
  return { durum: "tamam", işler: done };
}

// Dışarıya açık okuma uçları (yalnızca KV).
export async function fdRoute(u, env, now) {
  const p = u.pathname;
  if (p === "/fd/status") {
    const plan = await kvGet(env, "fd:plan", {});
    const age = (t) => (t ? Math.round((now.getTime() - t) / 60000) : null);
    const comps = Object.fromEntries(FD_COMPS.map((c) => [c, { puan_yaş_dk: age(plan["puan:" + c] > now.getTime() ? 0 : plan["puan:" + c]),
      sezon_yaş_dk: age(plan["sezon:" + c] > now.getTime() ? 0 : plan["sezon:" + c]) }]));
    return { kaynak: "football-data.org v4 (ücretsiz paket)", anahtar_tanımlı: !!env.FOOTBALL_DATA_ORG_KEY, kilit: await kvGet(env, "fdblock"),
      maç_listesi_yaş_dk: age(plan.maçlar), yarışmalar: comps, son_çalışma: await kvGet(env, "fd:lastrun"),
      bugünkü_kullanım: await kvGet(env, "fd:usage:" + iso(now), { istek: 0, hata: 0 }), şimdi: now.toISOString() };
  }
  if (p === "/fd/matches") return (await kvGet(env, "fd:matches")) || { maçlar: [], durum: "henüz veri yok" };
  if (p === "/fd/standings") {
    const out = { şimdi: now.toISOString(), tablolar: {} };
    for (const c of FD_COMPS) { const s = await kvGet(env, "fd:standings:" + c); if (s) out.tablolar[c] = s; }
    return out;
  }
  if (p === "/fd/season") {
    const c = (u.searchParams.get("comp") || "").toUpperCase();
    if (!FD_COMPS.includes(c)) return { hata: "comp şunlardan biri olmalı: " + FD_COMPS.join(", ") };
    return (await kvGet(env, "fd:season:" + c)) || { maçlar: [], durum: "henüz veri yok" };
  }
  return null;
}
