# AI agents

Small agents I build for business problems or operations, with all the checks. the folder runs on its own and has its own tests.

| Folder | What it is | Stack |
|---|---|---|
| [`grant-finder-worker`](grant-finder-worker) | Finds open federal grants for a small organization. Live on [intervalstudio.dev](https://intervalstudio.dev). | JavaScript, Cloudflare Workers, Gemini API, Grants.gov API |
| [`grant-finder-openai`](grant-finder-openai) | The same grant finder rebuilt as an agent: a tool that waits for human approval, an output guardrail, structured output. | Python, OpenAI Agents SDK, Grants.gov API |

## How I build them

- **A person approves before the agent acts** The grant finder shows you its search phrases and waits.
- **The model chooses, it doesn't invent.** Answers are always checked against the source data, and anything the source didn't return is thrown out.
- **When something breaks, you still get something useful.** if the model's answer is unusable, the plain search results come back instead of an error.
- **Keys stay on the server.** Nothing secret goes in the page or the repo.
- **Tests run without a key.** The agent tests replay scripted model turns, so anyone can run them.

## Also check out: 

- [Warmline](https://github.com/YummyAmy/Warmline) writes cold-outreach openers with the Anthropic API, with server-side limits and a checker for AI-sounding phrases.
- [Newsletter Signals](https://github.com/YummyAmy/newsletter-signals) analyzes newsletter exports entirely in the browser, so no subscriber data leaves your device.

© 2026 Amy U. All rights reserved. This code is public to read.
