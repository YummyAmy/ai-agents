"""Grants.gov search and the plain logic around it. No model in here, so it can be tested on its own."""

from __future__ import annotations

import json
import re
import time
import urllib.request
from datetime import datetime, timezone

SEARCH_URL = "https://api.grants.gov/v1/api/search2"


def clean_words(words) -> list[str]:
    """Search phrases come from a model, so treat them as untrusted: strip odd characters,
    cap the length, drop duplicates (case-insensitive) and keep at most four."""
    out: list[str] = []
    for w in words if isinstance(words, list) else []:
        w = re.sub(r"\s+", " ", re.sub(r"[^\w\s&'-]", " ", str(w or ""))).strip()[:40]
        if w and w.lower() not in (x.lower() for x in out):
            out.append(w)
    return out[:4]


def parse_us(d) -> float | None:
    """Grants.gov dates are MM/DD/YYYY. Returns a UTC timestamp in ms, or None."""
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", str(d or "").strip())
    if not m:
        return None
    dt = datetime(int(m[3]), int(m[1]), int(m[2]), tzinfo=timezone.utc)
    return dt.timestamp() * 1000


def build_pool(lists, keywords, now_ms: float | None = None):
    """Merge the hit lists from every phrase into one pool of open grants.
    Drops listings that have closed or aren't posted/forecasted, merges duplicates by id,
    ranks by how many phrases found each one, and keeps the top 40."""
    now_ms = time.time() * 1000 if now_ms is None else now_ms
    today = now_ms - 864e5
    by_id: dict[str, dict] = {}
    for k, hits in enumerate(lists):
        for h in hits or []:
            if not h.get("id") or not h.get("title"):
                continue
            close = parse_us(h.get("closeDate"))
            if close is not None and close < today:
                continue
            status = h.get("oppStatus") or ""
            if status and status.lower() not in ("posted", "forecasted"):
                continue
            gid = str(h["id"])
            if gid in by_id:
                by_id[gid]["hits"] += 1
                continue
            by_id[gid] = {
                "id": gid, "number": h.get("number") or "", "title": str(h["title"]),
                "agency": h.get("agencyName") or h.get("agencyCode") or "",
                "openDate": h.get("openDate") or "", "closeDate": h.get("closeDate") or "",
                "status": status.lower(), "hits": 1, "word": keywords[k],
            }
    pool = sorted(by_id.values(), key=lambda g: -g["hits"])[:40]
    return by_id, pool


def present(grants: list[dict], reasons: dict[str, str] | None = None) -> list[dict]:
    """Shape grants for the person: drop internal fields, add a reason and a Grants.gov link."""
    reasons = reasons or {}
    out = []
    for g in grants[:8]:
        g = {k: v for k, v in g.items() if k not in ("hits", "word")}
        g["why"] = reasons.get(g["id"], "")[:300]
        g["link"] = "https://www.grants.gov/search-results-detail/" + g["id"]
        out.append(g)
    return out


def search_grants_gov(keyword: str, rows: int = 25) -> list[dict] | None:
    """One Grants.gov search2 call (public, no key). Returns the hits, or None if the call failed."""
    body = json.dumps({"keyword": keyword, "oppStatuses": "forecasted|posted", "rows": rows}).encode()
    req = urllib.request.Request(
        SEARCH_URL, data=body, method="POST",
        headers={"content-type": "application/json", "accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.load(r)
    except Exception:
        return None
    if d.get("errorcode") not in (0, None):
        return None
    hits = (d.get("data") or {}).get("oppHits")
    return hits if isinstance(hits, list) else []
