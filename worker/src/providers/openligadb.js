// Sağlayıcı ADAYI: OpenLigaDB (api.openligadb.de) — anahtarsız, ücretsiz, topluluk tarafından girilen sonuçlar.
// DURUM: kayıtlı ama ETKİN DEĞİL. Kullanım koşulları (openligadb.de/lizenz) ve gerçek yanıt biçimi bu ortamdan
// doğrulanamadı (alan adı ağ izninde değil); etkinleştirmeden önce doğrulanmalı. Kapsam: Bundesliga (bl1), 2. Bundesliga (bl2).
// Sınırlar: dakika bilgisi yok (başlama saatinden TAHMİN edilir ve böyle işaretlenir); kart, değişiklik, şut, xG yok; yalnızca goller.
const BASE = "https://api.openligadb.de/";
const LEAGUES = { bl1: "D1", bl2: "D2" };

export function normMatch(x, shortcut, nowMs) {
  const ko = Date.parse(x.matchDateTimeUTC);
  const goals = (x.goals || []).slice().sort((a, b) => (a.matchMinute ?? 0) - (b.matchMinute ?? 0));
  let prev = [0, 0];
  const events = goals.map((g) => {
    const side = g.scoreTeam1 > prev[0] ? 0 : 1;
    prev = [g.scoreTeam1, g.scoreTeam2];
    return { dk: String(g.matchMinute ?? "?"), taraf: side, tür: "gol", ayrıntı: g.isOwnGoal ? "kendi kalesine" : g.isPenalty ? "penaltı" : "", oyuncu: g.goalGetterName || "" };
  });
  const last = goals.length ? [goals.at(-1).scoreTeam1, goals.at(-1).scoreTeam2] : [0, 0];
  const el = Math.floor((nowMs - ko) / 60000);
  const est = el <= 45 ? el : el <= 60 ? 45 : Math.min(90, el - 15); // ~15 dk devre arası varsayımı
  const state = x.matchIsFinished ? "bitti" : nowMs < ko ? "başlamadı" : el > 45 && el <= 60 ? "devre arası" : "oynanıyor";
  return { id: "old-" + x.matchID, ts: ko / 1000, div: LEAGUES[shortcut] || null, lig: x.leagueName || shortcut, ülke: "Almanya",
    ev: { id: x.team1?.teamId, ad: x.team1?.teamName }, dep: { id: x.team2?.teamId, ad: x.team2?.teamName },
    durum: state, dakika: Math.max(0, est), dakika_tahmini: true, uzatma: null, skor: last, olaylar: events };
}

export default {
  ad: "openligadb", etiket: "OpenLigaDB (anahtarsız, topluluk verisi; dakika tahminidir)", günlük_sınır: 1000, yedek: 0,
  hazır: () => ({ ok: true }),
  async günün_maçları(ctx, date) {
    const out = [];
    for (const sc of Object.keys(LEAGUES)) {
      const r = await ctx.request(`${BASE}getmatchdata/${sc}`, {}, null);
      out.push(...r.filter((x) => x.matchDateTimeUTC.slice(0, 10) === date).map((x) => normMatch(x, sc, ctx.now.getTime())));
    }
    return out;
  },
  async canlı(ctx, divs) {
    const out = [];
    for (const [sc, d] of Object.entries(LEAGUES)) {
      if (!divs.includes(d)) continue;
      const r = await ctx.request(`${BASE}getmatchdata/${sc}`, {}, null);
      out.push(...r.map((x) => normMatch(x, sc, ctx.now.getTime())).filter((m) => ["oynanıyor", "devre arası"].includes(m.durum)));
    }
    return out;
  },
};
