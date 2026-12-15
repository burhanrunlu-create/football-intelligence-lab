// Kesinleşmiş maç sonuçları katmanı — canlı veri sağlayıcısından BAĞIMSIZ.
// * Her kaynak ayrı bir modül: hazır(env) → {ok, neden}; sonuçlar(fetchJson, date) → normalize maç listesi.
// * Etkin kaynaklar RESULT_SOURCES değişkeniyle seçilir (virgüllü liste). Kullanım koşulları doğrulanmamış kaynak listede olmaz.
// * Bir kaynak hata verirse diğerleri denenir; 401/403'te kaynak kendini kilitler (API-Football ile aynı kural).
// * Kaynaklar arası çelişki (farklı skor) işaretlenir ve o maç "çelişkili" sayılır: değerlendirmeye girmez.
// * Her kayıt kaynağı ve alınma zamanıyla saklanır. Sonuç bulunamazsa sonuç üretilmez.

const FDORG_DIV = { PL: "E0", ELC: "E1", BL1: "D1", SA: "I1", PD: "SP1", FL1: "F1", DED: "N1", PPL: "P1" };

// TheSportsDB lig adları → football-data.co.uk lig kodu (eşlenemeyen ligde div boş kalır; eşleştirme takım adlarıyla yapılır).
const TSDB_DIV = { "English Premier League": "E0", "English League Championship": "E1", "English League 1": "E2", "English League 2": "E3",
  "Scottish Premiership": "SC0", "Scottish Premier League": "SC0", "Scottish Championship": "SC1", "Scottish League One": "SC2", "Scottish League 1": "SC2", "Scottish League Two": "SC3", "Scottish League 2": "SC3",
  "German Bundesliga": "D1", "German 2. Bundesliga": "D2", "Italian Serie A": "I1", "Italian Serie B": "I2", "Spanish La Liga": "SP1", "Spanish La Liga 2": "SP2", "Spanish Segunda Division": "SP2",
  "French Ligue 1": "F1", "French Ligue 2": "F2", "Dutch Eredivisie": "N1", "Belgian Pro League": "B1", "Belgian First Division A": "B1", "Portuguese Primeira Liga": "P1",
  "Turkish Super Lig": "T1", "Greek Superleague Greece": "G1", "Greek Super League": "G1" };

export const RESULT_PROVIDERS = {
  // football-data.org v4 — ücretsiz paket (kayıt + anahtar, dakikada 10 istek). Anahtar: Cloudflare gizli değişkeni FOOTBALL_DATA_ORG_KEY.
  "football-data.org": {
    etiket: "football-data.org (ücretsiz paket)",
    hazır: (env) => (env.FOOTBALL_DATA_ORG_KEY ? { ok: true } : { ok: false, neden: "API anahtarı tanımlı değil (FOOTBALL_DATA_ORG_KEY)." }),
    async sonuçlar(get, date, env) {
      // Önce fdorg.js'in önbelleği (son 90 dk içinde alınmış maç listesi bu günü kapsıyorsa): ek sorgu yapılmaz.
      const c = env.KV ? JSON.parse((await env.KV.get("fd:matches")) || "null") : null;
      const fresh = c && Date.now() - Date.parse(c.alındı) < 90 * 60e3 && (c.aralık || "").includes("dateFrom=") &&
        c.aralık.split("dateFrom=")[1].slice(0, 10) <= date && c.aralık.split("dateTo=")[1].slice(0, 10) >= date;
      const r = fresh ? { matches: null, _cache: c.maçlar.filter((m) => (m.başlama || "").slice(0, 10) === date) }
        : await get(`https://api.football-data.org/v4/matches?dateFrom=${date}&dateTo=${date}`, { "X-Auth-Token": env.FOOTBALL_DATA_ORG_KEY });
      if (r._cache) return r._cache.map((m) => ({ div: m.div === "CL" ? null : m.div, lig: m.lig, başlama: m.başlama, ev: m.ev, deplasman: m.deplasman,
        ev_tam: m.ev_tam, deplasman_tam: m.deplasman_tam, durum: m.durum, ms: m.durum === "bitti" ? m.ms : null, iy: m.durum === "bitti" ? m.iy : null,
        süre: m.süre, kaynak_id: String(m.id) }));
      return (r.matches || []).map((m) => ({
        div: FDORG_DIV[m.competition?.code] || null, lig: m.competition?.name, başlama: m.utcDate,
        ev: m.homeTeam?.shortName || m.homeTeam?.name, deplasman: m.awayTeam?.shortName || m.awayTeam?.name,
        ev_tam: m.homeTeam?.name, deplasman_tam: m.awayTeam?.name,
        durum: m.status === "FINISHED" ? "bitti" : m.status === "IN_PLAY" || m.status === "PAUSED" ? "oynanıyor" : m.status === "POSTPONED" ? "ertelendi" : m.status === "CANCELLED" ? "iptal" : "başlamadı",
        ms: m.score?.fullTime?.home == null ? null : [m.score.fullTime.home, m.score.fullTime.away],
        iy: m.score?.halfTime?.home == null ? null : [m.score.halfTime.home, m.score.halfTime.away],
        süre: m.score?.duration || null, kaynak_id: String(m.id),
      }));
    },
  },
  // TheSportsDB — resmî API, belgelerde herkese açık ücretsiz deneme anahtarı "123" (dakikada 30 istek). Canlı skor ücretli olduğundan
  // yalnızca maç sonrası sonuçlar için kullanılır. Topluluk verisidir: tek başına kesin sayılmaz, diğer kaynaklarla çapraz denetlenir.
  thesportsdb: {
    etiket: "TheSportsDB (ücretsiz anahtar, topluluk verisi)",
    hazır: () => ({ ok: true }),
    async sonuçlar(get, date) {
      const r = await get(`https://www.thesportsdb.com/api/v1/json/123/eventsday.php?d=${date}&s=Soccer`, {});
      return (r.events || []).map((e) => {
        const fin = /finished|^ft$|^aet$|^pen/i.test(e.strStatus || "");
        const ok = e.intHomeScore != null && e.intHomeScore !== "" && e.intAwayScore != null && e.intAwayScore !== "";
        return { div: TSDB_DIV[e.strLeague] || null, lig: e.strLeague, başlama: e.strTimestamp ? e.strTimestamp.replace(/(\+00:00)?$/, "Z").replace("ZZ", "Z") : `${e.dateEvent}T${e.strTime || "00:00:00"}Z`,
          ev: e.strHomeTeam, deplasman: e.strAwayTeam, durum: fin && ok ? "bitti" : e.strStatus || "bilinmiyor",
          ms: fin && ok ? [Number(e.intHomeScore), Number(e.intAwayScore)] : null, iy: null, kaynak_id: String(e.idEvent) };
      });
    },
  },
  // OpenLigaDB — anahtarsız, topluluk verisi (Bundesliga, 2. Bundesliga). Koşulları doğrulanmadan RESULT_SOURCES'a eklenmez.
  openligadb: {
    etiket: "OpenLigaDB (topluluk verisi)",
    hazır: () => ({ ok: true }),
    async sonuçlar(get, date) {
      const out = [];
      for (const [sc, div] of [["bl1", "D1"], ["bl2", "D2"]]) {
        const r = await get(`https://api.openligadb.de/getmatchdata/${sc}`, {});
        for (const x of r || []) {
          if ((x.matchDateTimeUTC || "").slice(0, 10) !== date) continue;
          const res = (k) => (x.matchResults || []).find((y) => y.resultTypeID === k);
          const ft = res(2), ht = res(1);
          out.push({ div, lig: x.leagueName, başlama: x.matchDateTimeUTC, ev: x.team1?.teamName, deplasman: x.team2?.teamName,
            durum: x.matchIsFinished ? "bitti" : "başlamadı/oynanıyor", ms: x.matchIsFinished && ft ? [ft.pointsTeam1, ft.pointsTeam2] : null,
            iy: ht ? [ht.pointsTeam1, ht.pointsTeam2] : null, kaynak_id: String(x.matchID) });
        }
      }
      return out;
    },
  },
};

export function enabledResultSources(env) {
  return String(env.RESULT_SOURCES || "").split(",").map((s) => s.trim()).filter((s) => s && RESULT_PROVIDERS[s]);
}

const key = (m) => `${m.div || m.lig}|${(m.başlama || "").slice(0, 10)}`;

// Birden çok kaynağın kayıtlarını birleştirir; aynı maçı (aynı gün + lig + benzer adlar) eşleştirir, skor çelişkisini işaretler.
export function merge(lists, simFn) {
  const out = [];
  for (const { kaynak, alındı, maçlar } of lists) {
    for (const m of maçlar) {
      if (m.durum !== "bitti" || !m.ms) continue;
      const hit = out.find((o) => key(o) === key(m) && simFn(o.ev, m.ev) >= 0.5 && simFn(o.deplasman, m.deplasman) >= 0.5);
      const rec = { kaynak, alındı, ms: m.ms, iy: m.iy };
      if (!hit) { out.push({ div: m.div, lig: m.lig, başlama: m.başlama, ev: m.ev, deplasman: m.deplasman, kaynaklar: [rec], ms: m.ms, iy: m.iy, çelişki: false }); continue; }
      hit.kaynaklar.push(rec);
      if (String(hit.ms) !== String(m.ms) || (hit.iy && m.iy && String(hit.iy) !== String(m.iy))) hit.çelişki = true;
      if (!hit.iy && m.iy) hit.iy = m.iy;
    }
  }
  return out;
}

// Etkin kaynaklardan bir günün sonuçlarını toplar. fetchJson(url, headers) → JSON (hata durumunda fırlatır, status alanıyla).
export async function collect(env, date, fetchJson, simFn, blocked = {}) {
  const lists = [], durum = {};
  for (const ad of enabledResultSources(env)) {
    const p = RESULT_PROVIDERS[ad];
    const h = p.hazır(env);
    if (!h.ok) { durum[ad] = `hazır değil: ${h.neden}`; continue; }
    if (blocked[ad]) { durum[ad] = `kilitli (${blocked[ad].durum})`; continue; }
    try {
      const maçlar = await p.sonuçlar(fetchJson, date, env);
      lists.push({ kaynak: ad, alındı: new Date().toISOString(), maçlar });
      durum[ad] = `tamam (${maçlar.filter((m) => m.durum === "bitti").length} biten maç)`;
    } catch (e) { durum[ad] = `hata: ${e.status || ""} ${String(e.message || e).slice(0, 120)}`; if (e.status === 401 || e.status === 403) durum[ad] += " — kilitlendi"; }
  }
  return { tarih: date, maçlar: merge(lists, simFn), kaynak_durumu: durum };
}
