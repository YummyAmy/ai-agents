# Grant finder on the OpenAI Agents SDK

The same grant finder as [`grant-finder-worker`](../grant-finder-worker), rebuilt as an agent with the OpenAI Agents SDK in Python.

You describe your organization. The agent proposes a few search phrases, you approve them, it searches Grants.gov, and it picks up to eight open grants with one plain reason each.

## How it's built

| Piece | What it does |
|---|---|
| `search_grants` tool | Searches the Grants.gov API for each phrase, drops closed listings, merges duplicates. Marked `needs_approval=True`, so the run pauses and the person sees the phrases before anything is searched. Reject them and the search never runs. |
| Run context | Holds every grant Grants.gov returned. The model never edits it. |
| `only_real_grants` output guardrail | Checks every picked id against the run context. One invented id trips it, and the person gets the plain search results instead. |
| Structured output | The agent must answer as `Picks` (a list of `id` + `why`), so there is nothing to parse by hand. |

The search phrases are cleaned before use (odd characters stripped, duplicates dropped, four at most), because they come from a model.

## Run it

```bash
pip install -r requirements.txt
export OPENAI_API_KEY=...        # your key, kept out of the code
python -m grant_finder "We run after-school reading programs for kids in rural counties."
```

## Tests

```bash
python -m pytest -q
```

The agent tests use the SDK's `ScriptedModel`, which plays back the model's turns, so they run with no API key and no network. They check that:

- the person is asked before any search runs, and a rejected search never runs
- a picked grant that Grants.gov never returned trips the guardrail, and the plain results come back instead
- approved runs return only real grants, with their reasons

The Grants.gov logic (date parsing, filtering closed listings, merging duplicates) has its own tests.
