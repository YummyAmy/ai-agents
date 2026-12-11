# Grant finder on a Cloudflare Worker

Small nonprofits miss grants they qualify for because searching Grants.gov takes time, and they don't always know the words a funder would use. This is the grant finder that runs on [intervalstudio.dev](https://intervalstudio.dev), pulled out on its own.

## How it works

1. **Plan.** You describe your organization in plain words. Gemini suggests 2 to 4 search phrases. You approve them before anything is searched.
2. **Search.** The worker sends each approved phrase to the Grants.gov `search2` API (public, no key), drops closed and expired listings, merges duplicates, and ranks what's left by how many phrases found it.
3. **Pick.** Gemini picks up to eight best fits from that list, each with one plain sentence on why.

The model only chooses and explains. Every pick is checked against the ids Grants.gov returned, so it can't invent a grant. If its answer is unusable, you get the search results instead of an error.

## Built for a public page

- The Gemini key lives in a Worker secret, never in the page
- Per-IP rate limit (16 requests an hour), request size cap, input length cap
- Falls back across three Gemini models if one is missing, busy or rate-limited, and remembers the last one that answered
- Phrases from the model are cleaned before they're used

## Files

| File | What's in it |
|---|---|
| `worker.js` | The endpoint, the Gemini calls and the Grants.gov search |
| `lib.js` | The plain logic: cleaning phrases, filtering and merging listings, checking picks, rate limiting |
| `test/lib.test.js` | Tests for `lib.js` |

## Run it

```bash
npm test                              # no key or network needed
npx wrangler secret put GEMINI_KEY    # then
npx wrangler dev
```

```bash
curl -X POST localhost:8787/api/grants -H 'content-type: application/json' \
  -d '{"step":"plan","profile":"We run after-school reading programs for kids in rural counties."}'
```
