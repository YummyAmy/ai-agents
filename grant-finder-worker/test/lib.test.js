import { test } from "node:test";
import assert from "node:assert/strict";
import { cleanWords, parseUS, buildPool, applyPicks, limited } from "../lib.js";

const NOW = Date.UTC(2026, 11, 11); // Dec 11, 2026

test("cleanWords strips odd characters, dedupes and keeps four", () => {
  assert.deepEqual(
    cleanWords(["Rural Health!", "rural health", "<script>literacy</script>", "STEM education", "food security", "extra"]),
    ["Rural Health", "script literacy script", "STEM education", "food security"]
  );
  assert.deepEqual(cleanWords("not a list"), []);
});

test("parseUS reads MM/DD/YYYY and rejects anything else", () => {
  assert.equal(parseUS("01/06/2027"), Date.UTC(2027, 0, 6));
  assert.equal(parseUS("2027-01-06"), null);
  assert.equal(parseUS(""), null);
});

test("buildPool drops closed listings, merges duplicates and ranks by hits", () => {
  const lists = [
    [
      { id: 1, title: "Rural clinics", closeDate: "03/01/2027", oppStatus: "posted" },
      { id: 2, title: "Expired", closeDate: "01/01/2025", oppStatus: "posted" },
      { id: 3, title: "Archived", oppStatus: "archived" }
    ],
    [
      { id: 1, title: "Rural clinics", closeDate: "03/01/2027", oppStatus: "posted" },
      { id: 4, title: "Literacy", oppStatus: "forecasted" }
    ],
    null // one search failed; the rest still count
  ];
  const { byId, pool } = buildPool(lists, ["rural health", "literacy", "x"], NOW);
  assert.deepEqual([...byId.keys()], ["1", "4"]);
  assert.equal(pool[0].id, "1");
  assert.equal(pool[0].hits, 2);
});

test("applyPicks drops ids the model made up", () => {
  const { byId, pool } = buildPool([[{ id: 1, title: "Real grant", oppStatus: "posted" }]], ["k"], NOW);
  const out = applyPicks([{ id: "999", why: "invented" }, { id: "1", why: "fits" }], byId, pool);
  assert.equal(out.length, 1);
  assert.equal(out[0].id, "1");
  assert.equal(out[0].why, "fits");
  assert.match(out[0].link, /grants\.gov\/search-results-detail\/1$/);
});

test("applyPicks falls back to the search results when no pick is valid", () => {
  const { byId, pool } = buildPool([[{ id: 1, title: "A", oppStatus: "posted" }, { id: 2, title: "B", oppStatus: "posted" }]], ["k"], NOW);
  const out = applyPicks(null, byId, pool);
  assert.deepEqual(out.map(g => g.id), ["1", "2"]);
  assert.equal(out[0].why, "");
});

test("limited allows max calls per hour per IP", () => {
  const seen = new Map();
  for (let i = 0; i < 3; i++) assert.equal(limited(seen, "1.1.1.1", 3, NOW), false);
  assert.equal(limited(seen, "1.1.1.1", 3, NOW), true);
  assert.equal(limited(seen, "1.1.1.1", 3, NOW + 3600e3 + 1), false); // an hour later
  assert.equal(limited(seen, "2.2.2.2", 3, NOW), false);              // other IPs unaffected
});
