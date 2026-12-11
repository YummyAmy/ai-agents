"""End-to-end runs of the agent with a scripted model: no API key, no network.
The SDK's ScriptedModel plays back the model's turns, so these tests check the real
approval pause, tool call and output guardrail."""

import asyncio
import json

import pytest
from agents import set_tracing_disabled
from agents.testing import ScriptedModel, assistant_message, function_call

from grant_finder import find_grants

set_tracing_disabled(True)

HITS = [
    {"id": 101, "title": "Rural Health Outreach", "agencyName": "HRSA", "oppStatus": "posted"},
    {"id": 202, "title": "Community Literacy", "agencyName": "ED", "oppStatus": "forecasted"},
]
PROFILE = "We run after-school reading programs for kids in rural counties."


def fake_search(calls):
    def search(keyword):
        calls.append(keyword)
        return HITS
    return search


def picks(*items):
    return assistant_message(json.dumps({"picks": [{"id": i, "why": w} for i, w in items]}))


def run(model, approve, calls):
    return asyncio.run(find_grants(PROFILE, approve=approve, model=model, search_fn=fake_search(calls)))


def test_approved_search_returns_real_picks():
    model = ScriptedModel([
        [function_call("search_grants", {"keywords": ["literacy", "rural health"]}, call_id="c1")],
        [picks(("202", "Funds reading programs like yours."))],
    ])
    asked, calls = [], []
    out = run(model, lambda kw: asked.append(kw) or True, calls)
    assert asked == [["literacy", "rural health"]]    # the person saw the phrases first
    assert calls == ["literacy", "rural health"]       # and only then did the search run
    assert out["guardrail"] == "passed"
    assert [g["id"] for g in out["results"]] == ["202"]
    assert out["results"][0]["why"] == "Funds reading programs like yours."


def test_invented_grant_trips_the_guardrail_and_falls_back():
    model = ScriptedModel([
        [function_call("search_grants", {"keywords": ["literacy"]}, call_id="c1")],
        [picks(("999", "A grant that does not exist."), ("101", "Real one."))],
    ])
    out = run(model, lambda kw: True, [])
    assert out["guardrail"] == "tripped"
    assert {g["id"] for g in out["results"]} == {"101", "202"}   # the plain search results
    assert all(g["why"] == "" for g in out["results"])


def test_rejected_phrases_are_never_searched():
    model = ScriptedModel([
        [function_call("search_grants", {"keywords": ["something off"]}, call_id="c1")],
        [picks()],
    ])
    calls = []
    out = run(model, lambda kw: False, calls)
    assert calls == []
    assert out["searched"] == [] and out["results"] == []


def test_short_description_is_refused():
    with pytest.raises(ValueError):
        asyncio.run(find_grants("hi", approve=lambda kw: True, model=ScriptedModel([])))
