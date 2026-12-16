// The Odds API v4 — ücretsiz paket (ayda 500 kredi). Anahtar yalnızca Cloudflare gizli değişkeni ODDS_API_KEY'de durur;
// tarayıcıya, depoya veya yanıtlara asla yazılmaz.
// Kredi: /odds isteği = pazar sayısı × bölge sayısı (burada h2h + totals, bölge eu → 2 kredi). /events ücretsizdir (0 kredi).
// Bütçe: ayda en fazla ODDS_MONTHLY (450; 50 kredi pay), günde en fazla ODDS_DAILY (14). Önce ücretsiz /events ile önümüzdeki
// 36 saatte maçı olan ligler bulunur; yalnızca onların oranı, lig başına günde en fazla bir kez (maç gününden önce) alınır.
// Yanıt başlığı x-requests-remaining 30'un altına düşerse ay sonuna kadar istek yapılmaz. 401: kilit (elle açılır). 429: 30 dk bekleme.
// /odds ucu yalnızca KV'den okur; ziyaretçi sayısı kaynağa ek istek doğurmaz.

export const ODDS_BASE = "https://api.the-odds-api.com/v4";
export const ODDS_SPORTS = {
  soccer_epl: "E0", soccer_efl_champ: "E1", soccer_england_league1: "E2", soccer_england_league2: "E3",
  soccer_germany_bundesliga: "D1", soccer_germany_bundesliga2: "D2", soccer_italy_serie_a: "I1", soccer_italy_serie_b: "I2",
  soccer_spain_la_liga: "SP1", soccer_spain_segunda_division: "SP2", soccer_france_ligue_one: "F1", soccer_france_ligue_two: "F2",
  soccer_netherlands_eredivisie: "N1", soccer_portugal_primeira_liga: "P1", soccer_turkey_super_league: "T1",
  soccer_belgium_first_div: "B1", soccer_greece_super_league: "G1", soccer_spl: "SC0",
};
export const ODDS_MONTHLY = 450, ODDS_DAILY = 14, ODDS_DAILY_MAX = 30, ODDS_COST = 2, ODDS_MIN_REMAINING = 30;
const HORIZON = 36 * 3600e3, EVENTS_EVERY = 6 * 3600e3, CLOSE_WINDOW = 3 * 3600e3;

// Günlük sınır esnek: ayın kalan kredisi kalan günlere bölünür (×1,5), en az ODDS_DAILY, en çok ODDS_DAILY_MAX.
// Maçsız günlerde harcanmayan kredi hafta sonuna kalır; ay toplamı ODDS_MONTHLY'yi asla aşmaz.
export function dailyCap(usedMonth, nowDate) {
  const y = nowDate.getUTCFullYear(), m = nowDate.getUTCMonth();
  const daysLeft = new Date(Date.UTC(y, m + 1, 0)).getUTCDate() - nowDate.getUTCDate() + 1;
  const fair = Math.floor((1.5 * Math.max(0, ODDS_MONTHLY - usedMonth)) / daysLeft);
  return Math.max(ODDS_DAILY, Math.min(ODDS_DAILY_MAX, fair));
}

const day = (d) => d.toISOString().slice(0, 10);
const month = (d) => d.toISOString().slice(0, 7);
async function kvGet(env, k, d = null) { const v = await env.KV.get(k); return v ? JSON.parse(v) : d; }
async function kvPut(env, k, v, days = 30) { await env.KV.put(k, JSON.stringify(v), { expirationTtl: days * 86400 }); }

const mean = (a) => (a.length ? a.reduce((s, x) => s + x, 0) / a.length : null);
const r2 = (x) => (x == null ? null : Math.round(x * 100) / 100);

// Bir maçın bahis şirketleri ortalaması (football-data.co.uk Avg sütunlarıyla aynı anlam): 1X2 ve 2,5 alt/üst.
export function normEvent(ev, div) {
  const H = [], D = [], A = [], O = [], U = [];
  let latest = null;
  for (const b of ev.bookmakers || []) {
    for (const m of b.markets || []) {
      if (m.last_update && (!latest || m.last_update > latest)) latest = m.last_update;
      if (m.key === "h2h") {
        const o = Object.fromEntries((m.outcomes || []).map((x) => [x.name, x.price]));
        if (o[ev.home_team] && o.Draw && o[ev.away_team]) { H.push(o[ev.home_team]); D.push(o.Draw); A.push(o[ev.away_team]); }
      } else if (m.key === "totals") {
        const ov = (m.outcomes || []).find((x) => x.name === "Over" && x.point === 2.5);
        const un = (m.outcomes || []).find((x) => x.name === "Under" && x.point === 2.5);
        if (ov && un) { O.push(ov.price); U.push(un.price); }
      }
    }
  }
  return { id: ev.id, div, başlama: ev.commence_time, ev: ev.home_team, deplasman: ev.away_team,
    AvgH: r2(mean(H)), AvgD: r2(mean(D)), AvgA: r2(mean(A)), "Avg>2.5": r2(mean(O)), "Avg<2.5": r2(mean(U)),
    şirket_1x2: H.length, şirket_altüst: O.length, oran_güncellendi: latest };
}

export async function oddsTick(env, nowDate = new Date(), fetchImpl = fetch) {
  if (!env.ODDS_API_KEY) return { durum: "anahtar yok" };
  const block = await kvGet(env, "odds:block");
  if (block) return { durum: "kilitli", ...block };
  const now = nowDate.getTime();
  const st = await kvGet(env, "odds:state", { events_t: 0, lig: {}, bekle: 0 });
  if (st.bekle && now < st.bekle) return { durum: "429 sonrası bekleme" };
  const mk = "odds:usage:" + month(nowDate), dk = day(nowDate);
  const usage = await kvGet(env, mk, { kredi: 0, gün: {}, kalan: null });
  if (usage.kalan != null && usage.kalan < ODDS_MIN_REMAINING) return { durum: "aylık kota korunuyor", kalan: usage.kalan };

  // 1) Ücretsiz /events: hangi liglerin önümüzdeki 36 saatte maçı var (6 saatte bir; tek tick'te en fazla 6 lig)
  let changed = false;
  if (now - (st.events_t || 0) >= EVENTS_EVERY) {
    const keys = Object.keys(ODDS_SPORTS);
    st.events_i = st.events_i || 0;
    for (let k = 0; k < 6; k++) {
      const sport = keys[(st.events_i + k) % keys.length];
      const r = await fetchImpl(`${ODDS_BASE}/sports/${sport}/events?apiKey=${env.ODDS_API_KEY}`);
      if (r.status === 401) { await kvPut(env, "odds:block", { t: nowDate.toISOString(), neden: "401: anahtar geçersiz" }, 365); return { durum: "kilitlendi" }; }
      if (r.status === 429) { st.bekle = now + 30 * 60e3; break; }
      if (!r.ok) continue;
      const evs = await r.json();
      const soon = evs.filter((e) => { const t = Date.parse(e.commence_time); return t > now && t - now <= HORIZON; });
      st.lig[sport] = { ...(st.lig[sport] || {}), yakın: soon.length, ilk: soon.length ? soon.map((e) => e.commence_time).sort()[0] : null,
        başlamalar: soon.map((e) => e.commence_time).sort(), kontrol: now };
    }
    st.events_i = (st.events_i + 6) % keys.length;
    if (st.events_i === 0) st.events_t = now;
    changed = true;
  }

  // 2) Ücretli /odds. Önce "açılış": maçı yaklaşan, bugün henüz oranı alınmamış ligler (ilk maçı en yakın olan önce).
  //    Sonra bütçe kalırsa "kapanış": 3 saat içinde başlayacak maçı olan ve o başlama saati için henüz kapanış oranı alınmamış ligler.
  //    Açılış–kapanış farkı, modelin piyasadan önce doğru tarafı görüp görmediğini ölçmek için kullanılır (kapanış oranı değeri).
  const spentToday = usage.gün[dk] || 0;
  const cap = dailyCap(usage.kredi, nowDate);
  const nextStart = (v) => (v.başlamalar || []).find((t) => Date.parse(t) > now);
  const opening = Object.entries(st.lig)
    .filter(([, v]) => v.yakın > 0 && v.oran_gün !== dk)
    .sort((a, b) => (a[1].ilk || "").localeCompare(b[1].ilk || ""))
    .map(([k]) => [k, "açılış"]);
  const closing = Object.entries(st.lig)
    .filter(([, v]) => { const t = nextStart(v); return v.oran_gün && t && Date.parse(t) - now <= CLOSE_WINDOW && v.kapanış_için !== t; })
    .sort((a, b) => nextStart(a[1]).localeCompare(nextStart(b[1])))
    .map(([k]) => [k, "kapanış"]);
  const todo = [...opening, ...closing.filter(([k]) => !opening.some(([o]) => o === k))];
  const store = await kvGet(env, "odds:latest", { ligler: {} });
  let spent = 0;
  const snaps = [];
  for (const [sport, tür] of todo) {
    if (spentToday + spent + ODDS_COST > cap || usage.kredi + spent + ODDS_COST > ODDS_MONTHLY) break;
    const r = await fetchImpl(`${ODDS_BASE}/sports/${sport}/odds?apiKey=${env.ODDS_API_KEY}&regions=eu&markets=h2h,totals&oddsFormat=decimal&dateFormat=iso`);
    if (r.status === 401) { await kvPut(env, "odds:block", { t: nowDate.toISOString(), neden: "401: anahtar geçersiz" }, 365); return { durum: "kilitlendi" }; }
    if (r.status === 429) { st.bekle = now + 30 * 60e3; changed = true; break; }
    const used = Number(r.headers.get("x-requests-last") || ODDS_COST);
    const rem = r.headers.get("x-requests-remaining");
    spent += used;
    if (rem != null) usage.kalan = Number(rem);
    if (!r.ok) { st.lig[sport].hata = r.status; changed = true; continue; }
    const evs = await r.json();
    const div = ODDS_SPORTS[sport];
    const ms = evs.map((e) => normEvent(e, div));
    store.ligler[sport] = { div, alındı: nowDate.toISOString(), tür, maçlar: ms };
    if (tür === "açılış") st.lig[sport].oran_gün = dk;
    else st.lig[sport].kapanış_için = nextStart(st.lig[sport]);
    snaps.push({ sport, div, tür, alındı: nowDate.toISOString(), maçlar: ms.filter((m) => Date.parse(m.başlama) > now) });
    changed = true;
    if (usage.kalan != null && usage.kalan < ODDS_MIN_REMAINING) break;
  }
  if (spent) {
    usage.kredi += spent; usage.gün[dk] = spentToday + spent;
    // eski (başlamış) maçları at: depo yalnızca önümüzdeki maçları tutar
    for (const v of Object.values(store.ligler)) v.maçlar = v.maçlar.filter((m) => Date.parse(m.başlama) > now - 3 * 3600e3);
    store.güncellendi = nowDate.toISOString();
    await kvPut(env, "odds:latest", store, 7);
    // Oran geçmişi (gün başına tek anahtar): GitHub iş akışı bunu günlüğe arşivler; kapanış oranı değeri buradan hesaplanır.
    const hk = "odds:hist:" + dk;
    const hist = await kvGet(env, hk, []);
    await kvPut(env, hk, hist.concat(snaps), 10);
    await kvPut(env, mk, usage, 45);
  }
  if (changed) await kvPut(env, "odds:state", st, 30);
  return { durum: "tamam", harcanan: spent };
}

export async function oddsRoute(env, now) {
  const [store, st, usage, block] = await Promise.all([kvGet(env, "odds:latest", { ligler: {} }), kvGet(env, "odds:state", {}),
    kvGet(env, "odds:usage:" + month(now), { kredi: 0, gün: {}, kalan: null }), kvGet(env, "odds:block")]);
  return { kaynak: "The Odds API (bahis şirketleri ortalaması, bölge: eu)", anahtar_tanımlı: !!env.ODDS_API_KEY, kilit: block,
    şimdi: now.toISOString(), bütçe: { aylık_sınır: ODDS_MONTHLY, günlük_sınır: dailyCap(usage.kredi, now), bugün_harcanan: usage.gün[day(now)] || 0, bu_ay_harcanan: usage.kredi, kaynakta_kalan: usage.kalan },
    ligler_durum: st.lig || {}, ...store };
}

export async function oddsHistRoute(env, u, now) {
  const days = Math.min(9, Number(u.searchParams.get("days") || 3));
  const out = { şimdi: now.toISOString(), günler: {} };
  for (let i = 0; i <= days; i++) {
    const d = day(new Date(now.getTime() - i * 86400e3));
    const h = await kvGet(env, "odds:hist:" + d);
    if (h) out.günler[d] = h;
  }
  return out;
}
