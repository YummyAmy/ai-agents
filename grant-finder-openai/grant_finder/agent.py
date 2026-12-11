"""The grant finder as an OpenAI Agents SDK agent.

How a run goes:
1. The agent reads the organization's description and calls `search_grants` with 2-4 phrases.
2. That tool needs approval, so the run pauses and the person sees the phrases first.
   Approve and the search runs; reject and the agent is told no, and nothing is searched.
3. The tool searches Grants.gov and returns open listings only. Those ids are kept in the run context.
4. The agent answers with up to 8 picks, each with one reason.
5. An output guardrail checks every picked id against what Grants.gov returned. One invented id
   trips it, and the person gets the plain search results instead of a made-up grant.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable

from pydantic import BaseModel

from agents import (
    Agent,
    GuardrailFunctionOutput,
    OutputGuardrailTripwireTriggered,
    RunContextWrapper,
    Runner,
    function_tool,
    output_guardrail,
)

from .grants_gov import build_pool, clean_words, present, search_grants_gov

MAX_APPROVAL_ROUNDS = 3


@dataclass
class FinderContext:
    """Shared state for one run. The model never sees this directly."""
    profile: str
    search_fn: Callable[[str], list[dict] | None] = search_grants_gov
    found: dict[str, dict] = field(default_factory=dict)   # every grant Grants.gov returned, by id
    pool: list[dict] = field(default_factory=list)          # the ranked open grants shown to the model
    searched: list[str] = field(default_factory=list)


class Pick(BaseModel):
    id: str
    why: str


class Picks(BaseModel):
    picks: list[Pick]


@function_tool(needs_approval=True)
def search_grants(ctx: RunContextWrapper[FinderContext], keywords: list[str]) -> str:
    """Search Grants.gov for open federal grants.

    Args:
        keywords: 2 to 4 short search phrases (1 to 3 words each) that a grant listing about
            this organization's work would use, such as "rural health" or "literacy".
    """
    words = clean_words(keywords)
    if not words:
        return "No usable search phrases."
    lists = [ctx.context.search_fn(w) for w in words]
    if all(hits is None for hits in lists):
        return "Grants.gov did not respond. Tell the person to try again later."
    found, pool = build_pool(lists, words)
    ctx.context.found.update(found)
    ctx.context.pool = pool
    ctx.context.searched += words
    if not pool:
        return "No open grants matched these phrases."
    return "Open grants (id | title | agency | closes):\n" + "\n".join(
        f"{g['id']} | {g['title']} | {g['agency']} | {g['closeDate'] or 'not set'}" for g in pool
    )


@output_guardrail
async def only_real_grants(
    ctx: RunContextWrapper[FinderContext], agent: Agent, output: Picks
) -> GuardrailFunctionOutput:
    invented = [p.id for p in output.picks if p.id not in ctx.context.found]
    return GuardrailFunctionOutput(output_info={"invented_ids": invented}, tripwire_triggered=bool(invented))


INSTRUCTIONS = """You help small organizations find US federal grants they could apply for.
First call search_grants once with 2 to 4 short phrases (1 to 3 words each) that a grant listing
about this work would use in its title or synopsis. Prefer the field and the activity, such as
"rural health", "literacy", "STEM education" or "substance use prevention". No organization names, no places.
If the person rejects your phrases, try different ones.
Then pick up to 8 grants from the search results that this organization could most plausibly apply
for, best first. Use only ids that appear in the results. For each, write one plain sentence on why
it fits: no hype, no promises they will win. If nothing fits, return an empty list."""


def build_agent(model=None) -> Agent[FinderContext]:
    return Agent[FinderContext](
        name="Grant finder",
        instructions=INSTRUCTIONS,
        tools=[search_grants],
        output_type=Picks,
        output_guardrails=[only_real_grants],
        model=model,  # None uses the SDK's default OpenAI model
    )


async def find_grants(
    profile: str,
    approve: Callable[[list[str]], bool],
    *,
    model=None,
    search_fn: Callable[[str], list[dict] | None] = search_grants_gov,
) -> dict:
    """Run the agent end to end. `approve` is asked about each set of search phrases."""
    profile = profile.strip()[:1500]
    if len(profile) < 12:
        raise ValueError("Describe the organization in a sentence or two.")
    ctx = FinderContext(profile=profile, search_fn=search_fn)
    agent = build_agent(model)
    try:
        result = await Runner.run(agent, f"Organization: {profile}", context=ctx, max_turns=8)
        rounds = 0
        while result.interruptions:
            rounds += 1
            state = result.to_state()
            for item in result.interruptions:
                keywords = json.loads(item.arguments or "{}").get("keywords", [])
                if rounds <= MAX_APPROVAL_ROUNDS and approve(clean_words(keywords)):
                    state.approve(item)
                else:
                    state.reject(item, rejection_message="The person did not approve these search phrases.")
            result = await Runner.run(agent, state, max_turns=8)
        picks: Picks = result.final_output
        reasons = {p.id: p.why for p in picks.picks}
        chosen = [ctx.found[p.id] for p in picks.picks]
        guardrail = "passed"
    except OutputGuardrailTripwireTriggered:
        # The model named a grant Grants.gov never returned. Show the real search results instead.
        reasons, chosen, guardrail = {}, ctx.pool, "tripped"
    return {
        "searched": ctx.searched,
        "total": len(ctx.found),
        "guardrail": guardrail,
        "results": present(chosen, reasons),
    }
