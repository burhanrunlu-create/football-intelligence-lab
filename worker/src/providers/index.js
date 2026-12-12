// Canlı veri sağlayıcı kaydı. Yeni sağlayıcı: aynı arabirimi (hazır, günün_maçları, sakatlıklar?, canlı, istatistik?) uygulayan
// bir modül ekleyip buraya kaydedin; wrangler.toml'daki LIVE_SOURCE değişkeniyle seçilir. "paused" hiçbir dış sorgu yapmaz.
import apifootball from "./apifootball.js";
import openligadb from "./openligadb.js";
// openligadb: aday sağlayıcı; kullanım koşulları doğrulanmadan LIVE_SOURCE ile seçilmemeli.
export const PROVIDERS = { "api-football": apifootball, openligadb };
export function select(env) {
  const src = (env.LIVE_SOURCE || "paused").trim();
  if (src === "paused") return { durum: "duraklatıldı", neden: env.LIVE_PAUSE_REASON || "Canlı veri sorguları yönetici tarafından durduruldu." };
  const p = PROVIDERS[src];
  if (!p) return { durum: "hata", neden: `Bilinmeyen canlı veri kaynağı: ${src}` };
  const h = p.hazır(env);
  return h.ok ? { durum: "etkin", sağlayıcı: p } : { durum: "hazır değil", neden: h.neden, sağlayıcı: p };
}
