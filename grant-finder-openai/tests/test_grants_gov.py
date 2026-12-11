from datetime import datetime, timezone

from grant_finder.grants_gov import build_pool, clean_words, parse_us, present

NOW = datetime(2026, 12, 11, tzinfo=timezone.utc).timestamp() * 1000


def test_clean_words_strips_dedupes_and_keeps_four():
    assert clean_words(["Rural Health!", "rural health", "STEM education", "food security", "literacy", "extra"]) == [
        "Rural Health", "STEM education", "food security", "literacy"]
    assert clean_words("not a list") == []


def test_parse_us_reads_only_mm_dd_yyyy():
    assert parse_us("01/06/2027") == datetime(2027, 1, 6, tzinfo=timezone.utc).timestamp() * 1000
    assert parse_us("2027-01-06") is None
    assert parse_us(None) is None


def test_build_pool_drops_closed_merges_and_ranks():
    lists = [
        [{"id": 1, "title": "Rural clinics", "closeDate": "03/01/2027", "oppStatus": "posted"},
         {"id": 2, "title": "Expired", "closeDate": "01/01/2025", "oppStatus": "posted"},
         {"id": 3, "title": "Archived", "oppStatus": "archived"}],
        [{"id": 1, "title": "Rural clinics", "closeDate": "03/01/2027", "oppStatus": "posted"},
         {"id": 4, "title": "Literacy", "oppStatus": "forecasted"}],
        None,  # one search failed; the others still count
    ]
    found, pool = build_pool(lists, ["rural health", "literacy", "x"], NOW)
    assert list(found) == ["1", "4"]
    assert pool[0]["id"] == "1" and pool[0]["hits"] == 2


def test_present_adds_reason_and_link_and_caps_at_eight():
    grants = [{"id": str(i), "title": f"G{i}", "hits": 1, "word": "k"} for i in range(10)]
    out = present(grants, {"0": "fits"})
    assert len(out) == 8
    assert out[0]["why"] == "fits" and out[1]["why"] == ""
    assert out[0]["link"].endswith("/search-results-detail/0")
    assert "hits" not in out[0] and "word" not in out[0]
