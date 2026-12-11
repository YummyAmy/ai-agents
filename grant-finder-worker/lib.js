/* Pure logic for the grant finder: no network, no model, so it can be tested on its own. */

/* Search phrases from the model are untrusted text: strip odd characters, cap length,
   drop duplicates (case-insensitive) and keep at most four. */
export function cleanWords(list) {
  return (Array.isArray(list) ? list : [])
    .map(w => String(w || "").replace(/[^\w\s&'-]/g, " ").replace(/\s+/g, " ").trim().slice(0, 40))
    .filter(Boolean)
    .filter((w, i, all) => all.findIndex(x => x.toLowerCase() === w.toLowerCase()) === i)
    .slice(0, 4);
}

/* Grants.gov dates are MM/DD/YYYY. Returns a UTC timestamp, or null when there is no date. */
export function parseUS(d) {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(String(d || "").trim());
  return m ? Date.UTC(+m[3], +m[1] - 1, +m[2]) : null;
}

/* Merge the hit lists from every search phrase into one pool of open grants.
   - drops listings whose close date has passed, and any status other than posted/forecasted
   - merges duplicates by id and counts how many phrases found each one
   - ranks by that count and keeps the top 40 for the model to choose from */
export function buildPool(lists, keywords, now = Date.now()) {
  const today = now - 864e5, byId = new Map();
  lists.forEach((list, k) => (list || []).forEach(h => {
    if (!h?.id || !h?.title) return;
    const close = parseUS(h.closeDate);
    if (close !== null && close < today) return;
    if (h.oppStatus && !/^(posted|forecasted)$/i.test(h.oppStatus)) return;
    const prev = byId.get(String(h.id));
    if (prev) { prev.hits++; return; }
    byId.set(String(h.id), {
      id: String(h.id), number: h.number || "", title: String(h.title),
      agency: h.agencyName || h.agencyCode || "", openDate: h.openDate || "",
      closeDate: h.closeDate || "", status: (h.oppStatus || "").toLowerCase(),
      hits: 1, word: keywords[k]
    });
  }));
  return { byId, pool: [...byId.values()].sort((a, b) => b.hits - a.hits).slice(0, 40) };
}

/* The guardrail: keep only picks whose id came back from Grants.gov, so the model
   cannot add a grant that does not exist. If nothing valid is left, fall back to
   the top of the search pool instead of returning nothing. */
export function applyPicks(modelPicks, byId, pool) {
  const picks = (Array.isArray(modelPicks) ? modelPicks : []).filter(p => byId.has(String(p?.id)));
  const chosen = picks.length
    ? picks.slice(0, 8).map(p => ({ ...byId.get(String(p.id)), why: String(p.why || "").slice(0, 300) }))
    : pool.slice(0, 8).map(p => ({ ...p, why: "" }));
  return chosen.map(({ hits, word, ...g }) => ({
    ...g, link: "https://www.grants.gov/search-results-detail/" + encodeURIComponent(g.id)
  }));
}

/* Simple per-IP limiter: at most `max` calls per hour, and a cap on how many IPs it remembers. */
export function limited(map, ip, max, now = Date.now(), maxTracked = 5000) {
  const hour = 3600e3;
  const hits = (map.get(ip) || []).filter(t => now - t < hour);
  if (hits.length >= max) return true;
  if (!map.has(ip) && map.size >= maxTracked) map.delete(map.keys().next().value);
  hits.push(now); map.set(ip, hits);
  return false;
}
