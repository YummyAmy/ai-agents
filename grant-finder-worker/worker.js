/* Grant finder, as a Cloudflare Worker.

   POST /api/grants  { step: "plan",   profile }            -> { keywords, who }
   POST /api/grants  { step: "search", profile, keywords }  -> { searched, total, results }

   "plan":   the model turns a plain description into 2-4 search phrases. The person approves
             (or edits) them before anything is searched.
   "search": the approved phrases go to Grants.gov's public search2 API (no key needed). Closed
             listings are dropped, duplicates merged, and the model picks up to 8 best fits.
             Every result comes from Grants.gov's own list: the model only chooses and explains.

   The Gemini key lives in a Worker secret (GEMINI_KEY), never in the page. */

import { cleanWords, buildPool, applyPicks, limited } from "./lib.js";

const MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.6-flash"];
const GG = "https://api.grants.gov/v1/api/search2";
const GRANTS_PER_IP_PER_HOUR = 16;
const grantSeen = new Map();
let good = null; /* the last model that answered is tried first next time */

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: {
    "content-type": "application/json", "cache-control": "no-store",
    "x-content-type-options": "nosniff", "referrer-policy": "strict-origin-when-cross-origin"
  } });
}

/* Ask Gemini for JSON. Tries the last good model first, then the others; moves on only
   when a model is missing, busy or rate-limited (404/429/503). Returns null on failure. */
async function gemini(env, prompt, maxOutputTokens = 900) {
  for (const model of [good, ...MODELS].filter((name, i, all) => name && all.indexOf(name) === i)) {
    const generationConfig = { maxOutputTokens, responseMimeType: "application/json" };
    if (model !== "gemini-3.5-flash-lite") generationConfig.thinkingConfig = { thinkingLevel: "low" };
    let r = null;
    try {
      r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, {
        method: "POST",
        headers: { "content-type": "application/json", "x-goog-api-key": env.GEMINI_KEY },
        body: JSON.stringify({ contents: [{ role: "user", parts: [{ text: prompt }] }], generationConfig }),
        signal: AbortSignal.timeout(12000)
      });
    } catch { r = null; }
    if (r?.ok) {
      good = model;
      try {
        const data = await r.json();
        const text = (data.candidates?.[0]?.content?.parts || []).map(p => p.text || "").join("");
        const s = text.indexOf("{"), e = text.lastIndexOf("}");
        return JSON.parse(text.slice(s, e + 1));
      } catch { return null; }
    }
    if (r && ![404, 429, 503].includes(r.status)) return null;
  }
  return null;
}

async function searchGG(keyword) {
  try {
    const r = await fetch(GG, {
      method: "POST",
      headers: { "content-type": "application/json", "accept": "application/json" },
      body: JSON.stringify({ keyword, oppStatuses: "forecasted|posted", rows: 25 }),
      signal: AbortSignal.timeout(10000)
    });
    if (!r.ok) return null;
    const d = await r.json();
    if (d?.errorcode !== 0 && d?.errorcode !== undefined) return null;
    return Array.isArray(d?.data?.oppHits) ? d.data.oppHits : [];
  } catch { return null; }
}

async function grants(request, env) {
  if (request.method !== "POST") return json({ error: "method" }, 405);
  if (!env.GEMINI_KEY) return json({ error: "not_configured" }, 503);
  const ip = request.headers.get("cf-connecting-ip") || "anon";
  let body;
  try {
    const raw = await request.text();
    if (raw.length > 8000) return json({ error: "prompt_too_large" }, 413);
    body = JSON.parse(raw);
  } catch { return json({ error: "bad_request" }, 400); }
  const profile = String(body?.profile || "").trim().slice(0, 1500);
  if (profile.length < 12) return json({ error: "too_short" }, 400);
  if (limited(grantSeen, ip, GRANTS_PER_IP_PER_HOUR)) return json({ error: "rate_limited" }, 429);

  if (body.step === "plan") {
    const j = await gemini(env,
      "You help organizations search Grants.gov, the US federal grants listing. From the description below, choose 2 to 4 short search phrases " +
      "(1 to 3 words each) that a grant listing about this work would use in its title or synopsis. Prefer the field and the activity " +
      "(e.g. \"rural health\", \"literacy\", \"STEM education\", \"substance use prevention\"). No organization names, no places.\n\n" +
      "Description: " + JSON.stringify(profile) + "\n\nReply with ONLY JSON: {\"keywords\": [\"...\"], \"who\": \"<one short line describing the organization>\"}", 300);
    const keywords = cleanWords(j?.keywords);
    if (!keywords.length) return json({ error: "upstream" }, 502);
    return json({ keywords, who: String(j?.who || "").slice(0, 160) });
  }

  if (body.step === "search") {
    const keywords = cleanWords(body.keywords);
    if (!keywords.length) return json({ error: "no_keywords" }, 400);
    const lists = await Promise.all(keywords.map(searchGG));
    if (lists.every(l => l === null)) return json({ error: "grants_gov" }, 502);
    const { byId, pool } = buildPool(lists, keywords);
    if (!pool.length) return json({ results: [], searched: keywords, total: 0 });
    const j = await gemini(env,
      "An organization described itself like this: " + JSON.stringify(profile) + "\n\nThese are open federal grant listings from Grants.gov " +
      "(id | title | agency | closes):\n" + pool.map(p => `${p.id} | ${p.title} | ${p.agency} | ${p.closeDate || "not set"}`).join("\n") +
      "\n\nPick up to 8 that this organization could most plausibly apply for, best first. Use only ids from the list. For each, write one plain sentence " +
      "on why it fits (no hype, no promises they will win). Reply with ONLY JSON: {\"picks\": [{\"id\": \"...\", \"why\": \"...\"}]}", 1200);
    return json({ searched: keywords, total: byId.size, results: applyPicks(j?.picks, byId, pool) });
  }
  return json({ error: "bad_request" }, 400);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/api/grants") return grants(request, env);
    return json({ error: "not_found" }, 404);
  }
};
