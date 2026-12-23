# Twiggy Genie build plan and walkthrough

## What to prove first

Build one complete path that works from both a chat conversation and a separate MCP client. A user should be able to find one eligible meal, review it, change the quantity, approve it and see delivery status. The safety rules must still hold when the web interface is closed.

| Phase | Evidence to look for | Current state |
| --- | --- | --- |
| 1. Inspect the data | IDs survive import. The database has 120 restaurants and 3,000 dishes. | Complete with official v1 archive |
| 2. Build commerce | Different users see different carts. Server rejects allergy, diet and closed-restaurant conflicts. | Tested |
| 3. Publish the eight MCP tools locally | Tool discovery, typed arguments and checkout over an independent HTTP client | Tested |
| 4. Connect the assistant | Web chat uses the SDK, asks questions, proposes edits and waits for consent | Local mode tested. Gemini needs a server key. |
| 5. Add the web experience | Watch the trace, cart, approvals and order timeline on desktop and mobile | Browser checkout tested. Test microphone and speech on your device. |
| 6. Evaluate | Run all 40 requests. Record misses and add regression tests. | 35 met the local checks, 5 blocked due to catalogue gaps |
| 7. Release | Public repository, HTTPS host, persistent database, live MCP smoke test and anonymous walkthrough | Pending |

## Remaining work in priority order

1. Run the ZIP locally and reproduce the demo in the README. Read the eight tools and the confirmation code. Modify a small feature yourself and add a test. Record real development commits and AI assistance.
2. Enable Gemini through a private environment variable. Run the 40 cases again with a separate filename. Check the modes field for fallbacks and compare task success, constraint violations, cost and latency with the local baseline. Never use a browser-exposed API key.
3. Deploy a single container with persistent PostgreSQL. Add the public host, enable HTTPS, set provider limits and verify the health check, chat stream, group link and independent MCP client. Run the live tests again. Confirm the deployment will stay available through 31 January.
4. Before 27 December, 11:59 PM IST, review the public repository and history for secrets, verify both links in incognito and prepare the three-line summary. The competition page says the links lock after submission. Reserve time to test before submitting.

## A 20-minute practice walkthrough

| Minutes | Demonstration |
| --- | --- |
| 0–3 | Explain what is simulated. Set the city, diet and a peanut restriction. Search using a budget and ETA. |
| 3–6 | Expand the tool trace. Show the MCP client calling the same eight tools over HTTP and explain the bearer token. |
| 6–10 | Show a blocked allergen, a quantity edit, a stale preview and an order over ₹2,000. Explain the additional approval. |
| 10–13 | Track and cancel an order. Discuss the accelerated status simulator and server-sent events. |
| 13–16 | Open commerce.py and trace the transaction. Explain what happens when two requests try to use the same preview. |
| 16–19 | Present results.json and the search bug below. Explain why five sample requests are still unmet. |
| 19–20 | State the limitations, AI usage, release status and next improvement. |

### Three questions to rehearse

**Why does preview confirmation live in code?**

A model can misunderstand a question. The database knows which user owns the cart, whether the preview is fresh and whether it has already been consumed. The server checks all three before writing an order. In a local PostgreSQL test four simultaneous requests used the same ID. One succeeded and three were rejected.

**How does the agent decide when to ask?**

“Make it two” has a clear meaning with one current line. With zero or multiple lines, ask which dish. A missing safe match is another reason to stop. A preview changes no order state. A positive response advances checkout and high-value orders need a second affirmative turn.

**What went wrong during evaluation?**

The first run passed 32 of 40. The parser treated “chicken biryani for two” as a request for suggestions. After adding quantity-aware previews, the evaluator caught a chicken roll from a restaurant named Biryani Express. Combining the restaurant and dish names had let the two search tokens match different fields. Dish searches now require the words in the same dish name. The regression test exercises Hyderabad, where a genuine chicken biryani is available. Delhi still has no eligible dish and is recorded as a miss.
