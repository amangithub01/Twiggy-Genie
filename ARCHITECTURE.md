# Twiggy Genie architecture

[README](README.md) · [Live app](https://twiggy-genie-u2ko.onrender.com) · [Request flow](#request-flow) · [Data model](#data-model) · [Key trade-offs](#key-trade-offs) · [Code map](#code-map)

The same Python functions serve the chat agent, external MCP clients and web cart controls. Each path resolves the authenticated owner before it reads or changes a cart. Only the commerce backend can commit an order.

## System diagram

```mermaid
flowchart TD
    Web["React Web App"] -->|POST /api/chat| Genie["Genie Agent"]
    Genie -->|Parse| Rules["Local rules and catalogue retrieval"]
    Genie -->|Optional planning| Groq["Groq tool selection"]
    Groq -->|Fallback| Gemini["Gemini meal planning"]
    Gemini -->|Fallback| Rules
    Groq --> Policy["Python dialogue and approval checks"]
    Gemini --> Policy
    Rules --> Policy
    Policy --> SDK["MCP Python ClientSession"]
    SDK -->|In-process ASGI| MCP["Streamable HTTP /mcp · 8 tools"]
    External["External MCP client"] -->|Bearer token| MCP
    Web -->|Direct controls| REST["Authenticated REST adapters"]
    MCP --> Commerce["FastAPI commerce functions and guardrails"]
    REST --> Commerce
    Commerce <--> Store["Neon Postgres or SQLite"]
    Store --> Status["Cart and simulated order status"]
    Status --> SSE["SSE /api/events"]
    SSE --> Web
```

**Two streams serve different purposes.** `POST /api/chat` emits tool events, three-word chunks of the controller's composed text and a final result. `GET /api/events` checks authenticated user state every two seconds and pushes changes to the browser. The order simulator computes status on read.

## Request flow

Consider “Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I am vegetarian.”

1. **Identify the user.** HTTP middleware resolves the bearer token. Commerce functions get the owner from server context. A tool caller cannot supply a different owner.
2. **Interpret the request.** Genie extracts vegetarian, peanut exclusion, spice level 4 or higher, ₹300 and 30 minutes. Character bigram and trigram TF-IDF helps match misspelled dish names. Scores below 0.68 are discarded.
3. **Search the catalogue.** Use the delivery city and the supplied open flag. Filter by diet, allergens, price, cuisine, rating, spice and ETA. Dish-only searches require the query terms in one dish name. Restaurant descriptions never enter tool results or model context.
4. **Resolve ambiguity.** Genie can ask one clarifying question, show matching choices or act on an explicit add request. An unavailable item leaves the cart unchanged. “Show more” prioritizes unseen dishes. An availability question opens a search.
5. **Review the cart.** “2” sets the active quantity. “Twice” doubles it. The active line is the sole item or the last successful edit in this login. Genie asks which dish to edit when there is no unique target.
6. **Collect consent.** A valid preview and explicit confirmation are required. The controller handles approvals directly. A model proposal cannot authorize placement or cancellation.
7. **Record and track.** The backend commits the approved snapshot once. The browser receives updates, and external clients can call `track_order`.

### Provider routing

| Path | Execution | Failure handling |
| --- | --- | --- |
| Local controller | Handles direct commands, approvals, common quantity edits and fully understood meal requests. | Also handles free text when neither planner provides a usable plan. Language coverage is limited. |
| Groq | Up to four seconds to propose a call using the eight tool schemas. The controller consumes the search hints `action` and `quantity` before MCP execution. | A missing or retired default can trigger one switch from `openai/gpt-oss-20b` to `openai/gpt-oss-120b`. A 429 goes directly to Gemini when configured. |
| Gemini | Six-second overall deadline. Native `generateContent` uses a single `plan_meal` function. Flash-Lite uses [minimal thinking](https://ai.google.dev/gemini-api/docs/thinking). | The retired 2.5 Flash pin maps to the configured default. Other explicit model IDs take precedence. Supported 2.5 Flash variants use a zero thinking budget. |

- Providers receive the current request and function definitions. Bearer tokens, stored profiles, order history and raw tool results stay on the server. Text a user types may itself contain personal information.
- Validation and provider fallback happen before a proposed cart edit. A timeout cannot replay a committed edit through another provider.
- [Health diagnostics](DEPLOY.md#provider-verification-on-render) retain a classified last error across recovery. Per-turn `metrics.mode` and optional `metrics.fallback_from` identify the route used. Health responses omit keys, prompts and raw error bodies.

### Approval and transaction boundaries

| Event | Server behaviour |
| --- | --- |
| `preview_order` | Store the owner's current items, total, ETA, expiry and single-use confirmation ID for five minutes. |
| Cart edit, group contribution or profile change | Invalidate the previous preview. |
| Confirmation | Check ownership, expiry, current cart and restrictions. A missing, stale or consumed ID fails. |
| Total above ₹2,000 or the saved budget | Require another approval. The caller must set `confirm_extra` only after receiving it. |
| Successful placement | In one transaction, record the order, consume the preview, revoke sharing and empty the cart. PostgreSQL locks the owner row. SQLAlchemy version checks guard concurrent user changes. |

**External client responsibility.** The server verifies the ID and flags. An external assistant must display the preview, collect consent and obtain any second approval itself. See the [tool contract](README.md#tool-reference).

### Search preferences and voice

- Profile restrictions apply even to direct MCP calls. Chat filters narrow individual searches. Save persistent restrictions in **Preferences**. The catalogue covers listed allergens only.
- A range such as “500 to 1000” uses ₹1,000 as the requested ceiling. Recommendations account for quantity and the applicable budget. Changing the chat search budget leaves the stored approval threshold intact.
- Browser speech recognition fills an editable draft. The timer follows recognition events. Animation requires no second microphone stream. Common food and cart homophones are corrected while ambiguous approval phrases trigger review.
- Spoken replies use browser synthesis. Recognition may use a browser vendor's service. Microphone access requires a secure context. See [demo instructions](README.md#walkthrough).

### Distance and delivery

The browser requests a pin only after user action and compares it with city centres locally. Saved coordinates override the city centre. The street address is a label without geocoding.

| Calculation | Rule |
| --- | --- |
| Distance | Haversine distance from restaurant to pin or city centre. |
| Item ETA | Preparation minutes plus `ceil(3 × unrounded kilometres)`. The order retains the displayed distance when available. |
| Cart ETA | Maximum item ETA, assuming parallel preparation and travel. Multiple restaurants in one city are allowed. |
| Total | Sum of unit price times quantity for each line, in INR. |

| Elapsed time | Stage | Can cancel? |
| --- | --- | --- |
| 0 seconds | `PLACED` | Yes |
| 30 seconds | `ACCEPTED` | Yes |
| 60 seconds | `PREPARING` | Yes |
| 90 seconds | `OUT_FOR_DELIVERY` | No |
| 120 seconds | `DELIVERED` | No |

The accelerated simulation runs independently of the estimated delivery time. There is no live courier feed. Optional weather suggestions use the selected city centre.

## Data Model

[Storage definitions](storage.py) · [Commerce operations](commerce.py) · [Catalogue fields](data/README.md)

| Table | Relationship | Stored state and invariants |
| --- | --- | --- |
| `restaurants` | One restaurant to many dishes | Catalogue ID, city and JSON details. The supplied availability flag controls ordering. |
| `dishes` | Each dish belongs to a restaurant | Catalogue ID, restaurant foreign key and JSON menu attributes. Import checks counts, unique IDs and references. |
| `users` | One current cart per owner | Profile, account credentials when registered, dish ID to quantity map, preview, group link digest and expiry. The server looks up current prices and eligibility on changes. |
| `logins` | Many sessions per user | SHA-256 digest of an opaque token, 24-hour expiry and dialogue context including choices, filters and pending approval. |
| `orders` | Many orders per user | Snapshot of approved lines, prices, address and ETA plus creation time and cancellation state. Lookups use both order ID and owner. Older snapshots retain extra fields in storage. |

**Accounts.** Signup requires a name, city, delivery address, email and password. Argon2 protects passwords. Guests and evaluation users can use profile defaults.

**Group links.** A high-entropy link grants contribution access for one hour. The browser reads the secret from the URL fragment. The server checks both profiles, invalidates the host preview after a contribution and reserves approval for the owner. Replacement, revocation, a profile update or placement disables the link.

## Key Trade-offs

| Decision | Benefit | Limit and next step |
| --- | --- | --- |
| One app process with in-process MCP over ASGI | Preserves the protocol without calling the public host from chat. | Network behaviour needs a separate [SDK smoke test](smoke_mcp.py). Keep event streams unbuffered. |
| JSON catalogue and embedded cart | Simple seed and one owner row to lock for 3,000 menu entries. | Normalize frequently queried fields and add spatial indexes as the catalogue grows. |
| SQLite locally, Postgres on Render | Easy local startup and persistent hosted accounts. | Use Postgres for concurrent writers. Add migrations before changing a persistent schema. |
| Provider proposals with Python enforcement | Keeps authorization and data checks consistent across planners. | Local language coverage and browser speech support vary. Test real transcripts and monitor provider failures. |
| Read-time simulation with SSE | No delivery worker is required for the demo. | Each connection polls state. A change feed would reduce work at higher traffic. |
| Browser storage for demo sessions | Survives refresh when permitted. | Reduce XSS exposure with hardened cookies and CSRF protection in production. |

For public hosting, restrict hosts and origins, use HTTPS, enforce request-size and rate limits, cap model spending and clean up expired guest data. See [deployment guidance](DEPLOY.md).

## Code map

| Component | Entry points |
| --- | --- |
| React interface and voice | [Web source](web/src) · [Voice controls](web/src/Voice.js) |
| API, auth and streams | [FastAPI app](main.py) · [Storage](storage.py) |
| MCP tools and transaction checks | [Commerce](commerce.py) |
| Dialogue, retrieval and approvals | [Agent](agent.py) · [Retrieval](retrieval.py) |
| Provider routing and adapters | [Routing](llm.py) · [Groq](groq_planner.py) · [Gemini](gemini_planner.py) |
| Verification | [Regression suite](tests) · [MCP smoke test](smoke_mcp.py) · [Evaluation runner](evaluate.py) · [Recorded results](results.json) |

[Back to README](README.md) · [Reproduce the tests](README.md#reproduce-the-baseline)
