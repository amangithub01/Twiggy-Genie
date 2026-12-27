# Twiggy Genie architecture

The main design decision is to put the authority to change an order in one transaction. Every client reaches the same commerce functions. Model output can narrow a search or propose a cart edit. Groq can propose a checkout tool call. The controller rejects it unless the user explicitly confirms a valid preview through the approval flow. Models have no database connection or MCP bearer token.

```mermaid
flowchart TD
    A[React browser] -->|Chat and SSE| B[FastAPI and Genie]
    A -->|JSON cart and profile controls| D[Authenticated REST]
    B --> E[Local parser and TF-IDF index]
    B -. planning .-> P[Provider routing]
    P -->|First| Q[Groq function calling]
    P -->|Fallback| F[Gemini function calling]
    P -->|No usable result| E
    B -->|MCP Python ClientSession| C[Streamable HTTP /mcp]
    G[External MCP client] -->|Bearer token| C
    C --> H[Commerce functions and policy checks]
    D --> H
    H --> I[(PostgreSQL or SQLite)]
    I --> J[Status computed from elapsed time]
    J -->|SSE| A
    A -->|Confirmed order ID| K[Payments API]
    K --> I
    K -->|Test session| L[Stripe Checkout]
    L -->|Signed webhook| K
```

## Code map

| File | Responsibility |
| --- | --- |
| storage.py | Schema, seed, Argon2 passwords, opaque session tokens |
| commerce.py | Typed tools, filters, distance, cart, atomic checkout, tracking |
| main.py | HTTP boundaries, REST adapters, startup, auth, event streams and shared links |
| retrieval.py | Character bigram and trigram TF-IDF across the distinct base dish names |
| agent.py | Local interpretation, MCP client, dialogue state and approvals |
| llm.py | Shared HTTP client, provider deadlines, cooldowns and health |
| groq_planner.py | Groq OpenAI-compatible tool schemas, selection, validation and token usage |
| gemini_planner.py | Gemini native function calling, response validation, usage and safe diagnostics |
| payments.py | Stripe test sessions, verified returns, signed webhook events and simulated QR confirmation |
| web/src | React components, streamed updates, styling, custom SVG art |
| tests/test_flow.py | Isolated SQLite regressions |
| smoke_mcp.py | Network client that exercises the actual Streamable HTTP endpoint |
| evaluate.py | End-to-end HTTP runner consuming the supplied sample requests |

## Data model

- **Restaurant → Dish** uses the catalogue IDs and the restaurant foreign key. The immutable data stays in JSON on each row. The import checks counts, uniqueness and the restaurant references.
- **User → Login** is one to many. Sessions last 24 hours. The database stores a SHA-256 digest of an opaque random token. Passwords use Argon2. Login context holds the last choices, constraints and pending confirmation. The web demo stores the bearer in local storage. Protect against XSS and move production sessions to hardened cookies with CSRF protection.
- **Registration** requires email and password plus a profile containing a name, city and delivery address. Login uses email and password. Guest and evaluation profiles retain their default values.
- **User → Cart** is one current cart embedded in the user row as dish ID to quantity. One row simplifies locking for this catalogue size. The server looks up current prices and dietary flags for every change. Multiple venues in one city are allowed. The displayed estimate is the slowest item assuming parallel preparation and travel. The simulation charges no delivery fees or taxes.
- **User → Order** is one to many. Orders store a snapshot of approved lines, prices, address and ETA. Queries include both user ID and order ID. Existing receipts survive cart changes.
- **Group links** are one-hour high-entropy capabilities stored as digests. The URL fragment is read by the browser. Logged-in guests can only contribute eligible items through that link. Both profiles are checked. A contribution invalidates the host preview. Only the owner checks out. Replacing or revoking the link, updating the profile or completing checkout disables the old link.

## From “spicy under ₹300” to a receipt

1. Resolve the bearer token in HTTP middleware. The server supplies the identity to the commerce layer. Requests cannot select another owner.
2. Parse the utterance into a typed plan. Local mode combines rules with catalogue-name similarity for misspellings. A matching score below 0.68 is discarded. Groq selects a function using schemas from the co-hosted MCP server. Its restaurant search adapter accepts two extra hints (action and quantity) that the controller consumes before MCP execution. Gemini uses the native generateContent API and a single plan_meal function. The provider layer validates proposals before the controller runs tools. A failed inference can switch providers without replaying a cart mutation. Direct model requests to place or cancel an order cannot bypass the explicit dialogue branches. Numeric replies set the active item quantity, and “twice” doubles it. The active dish comes from the most recent successful web or chat edit in this login or the sole remaining cart item. A cart with multiple items and no active dish requires clarification. No model call handles an approval.
3. Filter open restaurants in the delivery city, then dietary flags, allergens, price, rating, spice and ETA. Exact dish searches match tokens in the same dish name. Restaurant descriptions never enter the model context or tool results. The opening flag in the supplied data is authoritative.
4. Estimate travel as Haversine kilometres times three minutes per kilometre, rounded up. Add preparation minutes. Use the unrounded distance for ETA and store the displayed distance with each order item. Older orders can omit it. Coordinates override the city centre. The browser requests location only on explicit action and compares the result with public city centres locally. The user saves the coordinate pair with the profile. Street text is a delivery label and has no geocoder.
5. Ambiguity triggers one question. A specific order can update the cart. Allergy and diet constraints are checked against the stored user profile even for direct tool calls. Preferences mentioned only in a chat turn are search filters. Record permanent restrictions in Preferences. The data describes listed allergens only and cannot establish real kitchen safety.
6. A preview snapshots the cart, total and ETA with a server-generated ID valid for five minutes. The ID lives on the owner row. Any cart or profile change invalidates it. After a clear affirmative response, Genie checks whether another confirmation is required. High-value orders above ₹2,000 and totals above the profile budget require an extra flag at the tool boundary. External clients are responsible for obtaining explicit consent before presenting a valid ID and asserting the extra flag.
7. In one database transaction the server locks the owner row on PostgreSQL, rechecks the snapshot and restrictions, records the order, consumes the preview, revokes sharing and clears the cart. SQLAlchemy version checks guard concurrent user updates. Retrying the same confirmation fails. SQLite is for local testing.
8. Status advances every 30 seconds through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED. Cancellation is allowed through PREPARING. The server computes state on read and pushes changes through an authenticated SSE stream every two seconds. The simulated clock is accelerated relative to the quoted ETA.

## Payment and audio boundaries

QR confirmation uses `POST /api/payments/qr/confirm`. The server locks the customer’s order, rejects cancellations, and reads the stored total. It records `qr_demo_paid` in the order summary so earlier receipts default to unpaid without a migration. Retries are idempotent. A pending Stripe session is checked and expired before switching methods. The QR embeds an invalid test address, amount, short display ID and full reference. It never initiates a bank transaction.

Stripe test checkout runs separately from order placement. The server resolves the authenticated owner and reads prices from the confirmed order, converts INR to paise and reuses open sessions. The test_payments row belongs to one order and records the Stripe session ID and verified payment state. Only a session retrieved from Stripe or a signed completion event can mark a Stripe payment verified. Both paths check the session, order, test mode, currency, amount and status. Test payments have no effect on the delivery clock. The demo does not model refunds or close an already opened Stripe session when cancelling an order.

Browser speech recognition writes to the editable draft. The timer follows recognition start and end events. The animation indicates listening without requesting a second microphone stream. Sending and order approval remain explicit user actions. Browsers require a secure context for microphone access. An optional Caddy reverse proxy terminates HTTPS and forwards the web, API, event stream and MCP traffic on one origin.

## Trade-offs and next work

A single process serves the compiled client and API. The agent uses the MCP SDK over in-process ASGI HTTP. This avoids a self-network dependency and preserves the protocol. A separate network smoke test covers external connectivity. The catalogue scan is small here. At higher load, normalize menu attributes, index spatial data and replace polling with a change feed.

The web assistant streams tool events and chunks of the composed response. Free-text turns try Groq, Gemini and local interpretation in order, skipping unavailable providers. The deterministic controller composes the final text. Local mode has limited language coverage. Browser speech recognition may use a browser vendor's service. Weather requests use only the selected city's coordinates.

For exposed hosting use HTTPS, restricted allowed hosts, request-size and rate limits, model spend limits and guest-data cleanup. Add database migrations before changing the schema of a persistent deployment. This is a simulation and does not collect payments or dispatch food.
