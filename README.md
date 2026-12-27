# Twiggy Genie

Order simulated meals by chat, voice or any compatible MCP client across **120 restaurants, 3,000 menu entries and six Indian cities**.

[![Live Demo on Render](https://img.shields.io/badge/Live_Demo-Render-087F5B?logo=render)](https://twiggy-genie-u2ko.onrender.com)
[![119/119 Tests](https://img.shields.io/badge/Tests-119%2F119-16803D)](#recorded-results)
[![35/40 Eval and 0 Violations](https://img.shields.io/badge/Eval-35%2F40_%C2%B7_0_violations-2563EB)](#recorded-results)
[![8 MCP Tools](https://img.shields.io/badge/MCP-8_tools-7048E8)](#tool-reference)

**[Open the live app](https://twiggy-genie-u2ko.onrender.com)** · [Chat with Genie](https://twiggy-genie-u2ko.onrender.com/#chat) · [Architecture](ARCHITECTURE.md) · [Build plan](PLAN.md) · [Results](results.json) · [Environment template](.env.example)

![Desktop interface](docs/desktop.png)

[Mobile screenshot](docs/mobile.png) · [Deployment guide](DEPLOY.md) · [Download source](https://github.com/amangithub01/Twiggy-Genie/archive/refs/heads/main.zip)

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Try the Live Demo & Test Logins](#try-the-live-demo--test-logins)
3. [Feature Status](#feature-status)
4. [MCP Server & Tool Contract](#mcp-server--tool-contract)
5. [Local Setup & Running](#local-setup--running)
6. [Environment Variables](#environment-variables)
7. [Evaluation & Reproducible Tests](#evaluation--reproducible-tests)
8. [AI Usage Log & Sources](#ai-usage-log--sources)

## Architecture Overview

Genie and external assistants share eight authenticated tools. Python checks the user's profile, cart and approval before the backend records an order.

```mermaid
flowchart TD
    Web["React Web App"] -->|POST /api/chat| Agent["Genie Agent"]
    Agent -->|Free text| Groq["Groq"]
    Groq -->|Fallback| Gemini["Gemini"]
    Gemini -->|Fallback| Local["Local rules"]
    Agent -->|Direct commands| Local
    Groq --> Guard["Python guardrails"]
    Gemini --> Guard
    Local --> Guard
    Guard --> MCP["Streamable HTTP /mcp · 8 tools"]
    Client["External MCP client"] -->|Bearer token| MCP
    MCP --> API["FastAPI commerce backend"]
    Web -->|Cart controls| API
    API <--> DB["Neon Postgres or SQLite"]
    API --> Events["SSE /api/events"]
    Events --> Web
```

[Follow one request](ARCHITECTURE.md#request-flow) · [Data model](ARCHITECTURE.md#data-model) · [Key trade-offs](ARCHITECTURE.md#key-trade-offs)

## Try the Live Demo & Test Logins

**[Launch Twiggy Genie on Render](https://twiggy-genie-u2ko.onrender.com)**

| Access | How to start |
| --- | --- |
| Guest | Open a fresh browser profile for an isolated cart. No signup or API key required. |
| Shared demo | Choose **Log in** with `round2-demo@twiggy.example` and `TryGenie-27-Demo`. |
| Personal account | Choose **Log in → Create account**. Enter name, email, password, city and delivery address. Guest orders stay in the original session. |

> The shared account exposes its profile and orders to other visitors. Use fictional details and leave GPS off. A fresh local database has no shared login.

### Walkthrough

1. Open **Preferences** as a guest. Choose Bengaluru, vegetarian, peanut allergy and a ₹500 budget.
2. In [Genie chat](https://twiggy-genie-u2ko.onrender.com/#chat), ask “Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I am vegetarian.” Expand the tool trace.
3. Say “make it two”. Check the new quantity, total and ETA. Say “yes” to approve the preview. Confirm again if prompted.
4. Open **My orders** or ask “track order”. Try “cancel last order” before dispatch.
5. Start a **New chat** and ask “show the desert menu”, then “what other things are there?” New chat resets the dialogue and keeps the cart.

<details>
<summary>Explore Discover, voice, location and group ordering</summary>

- **Discover** shows up to six featured dishes from open restaurants. Use thumbnails, arrow keys or a swipe. Select the restaurant name, rating, details or **Add to cart** to save a serving. Select again to see the cart. **Add one** increases quantity.
- **View menu** opens the restaurant. **Overview** and **Diet & allergens** leave the cart unchanged. **Like** and **Skip** affect Top picks until you leave or change the profile. Escape closes dialogs. Narrow screens use bottom navigation and reduced motion skips transitions.
- **Voice** works best in a supported browser on HTTPS or [localhost](http://127.0.0.1:8000). Allow microphone access, dictate, stop, review the editable draft and send. Animated bars indicate listening. The browser may send audio to its speech service. Enable spoken replies for typed messages or use the speaker beside a reply.
- **Location** uses one permission-based GPS reading. Check the nearest supported city within 60 km and save the pin. Use **Update GPS** or **Remove pin** to change it. Otherwise choose the city manually. The street address is a label. [How ETA works](ARCHITECTURE.md#distance-and-delivery)
- **Group orders** use a private link. Open it in another browser profile, select the host city and use **Group add**. Only the host can confirm.

</details>

## Feature Status

| India AI Open requirement | Status | Behaviour and limits |
| --- | --- | --- |
| M1 · Auth and profiles | Implemented | Argon2 passwords, 24-hour sessions, per-user carts and orders, address, diet, allergens and budget. |
| M2 · Commerce API | Implemented | Filter open restaurants by cuisine, diet, price, rating, spice and ETA. Browse menus, edit quantities, track and cancel simulated orders. |
| M3 · MCP server | Verified | [Eight typed tools](#tool-reference) over Streamable HTTP with bearer auth. No OAuth discovery. |
| M4 · Genie agent | Implemented | Multi-turn edits and swaps, clarification, preview and explicit approval. Ambiguous speech such as “place disorder” requests review. |
| M5 · Guardrails | Implemented | Python enforces profile restrictions and approval rules. Restaurant descriptions stay outside model context. Listed allergens cannot establish kitchen safety. |
| M6 · Evaluation | Measured | [40 sample intents](#recorded-results), five catalogue misses and zero detected constraint violations. |
| G1 · Streaming | Implemented | Tool events and chunks of the composed reply appear in chat. |
| G2 · Preference memory | Limited | “My usual” recalls the latest non-cancelled order for review. |
| G3 · Order updates | Implemented | Authenticated SSE pushes changes. The simulator advances every 30 seconds. |
| Bonus · Voice in/out | Browser-dependent | Microphone input manually verified. Dictated messages get spoken replies when supported. |
| Bonus · Hinglish | Partial | Try “bhai 300 ke andar kuch spicy veg khana order kar do peanuts nahi”. Richer phrasing depends on the planner. |
| Bonus · Group orders | Implemented | One-hour links, eligibility checks for both profiles and host-only confirmation. |
| Bonus · Time and weather | Implemented | India-time suggestions and optional city-level weather. Lookup failure falls back to time of day. |

**Service area** · Bengaluru, Chennai, Delhi, Hyderabad, Mumbai and Pune. Switch the delivery profile to search another city.

**What happens on a miss?** Genie explains the unavailable item and leaves the cart unchanged. Ask for alternatives to broaden the search. “Show more” prioritizes unseen dishes. An explicit non-veg request narrows a mixed profile. Egg has a separate label. The catalogue lacks verified vegan data, so Genie declines vegan requests.

## MCP Server & Tool Contract

### Get a test token

Each `POST /api/eval/token` creates a fresh user. Supported diets are `veg`, `eggetarian`, `nonveg` and `jain`.

```sh
curl -fsS https://twiggy-genie-u2ko.onrender.com/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Copy the value from `{"token":"..."}` into MCP Inspector or another client. Keep the token private. It expires after 24 hours.

| Client setting | Value |
| --- | --- |
| Transport | Streamable HTTP |
| Remote endpoint | `https://twiggy-genie-u2ko.onrender.com/mcp` |
| Header | `Authorization: Bearer <token>` |

<details>
<summary>Connect to a local server</summary>

```sh
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Use the returned token with `http://127.0.0.1:8000/mcp`. See the [local REST schema](http://127.0.0.1:8000/docs).

</details>

### Tool reference

| Tool | Example arguments | Result or rule |
| --- | --- | --- |
| `search_restaurants` | `{"max_price":300,"min_spice":4,"max_eta":30}` | Matching open restaurants and eligible dishes. Prices are INR per serving. |
| `get_menu` | `{"restaurant_id":"R001"}` | Full menu with labels. Eligibility is checked again on add. |
| `add_to_cart` | `{"dish_id":"D0001","quantity":1}` | Modes include `add`, `set`, `remove` and `clear`. Use `replace_dish_id` for swaps. |
| `view_cart` | `{}` | Current cart and total. |
| `preview_order` | `{}` | Five-minute, single-use `confirmation_id` and order summary. |
| `place_order` | `{"confirmation_id":"<from preview>"}` | Requires a valid preview. Obtain approval first. |
| `track_order` | `{"order_id":"<from place_order>"}` | Current simulated stage. |
| `cancel_order` | `{"order_id":"<from place_order>"}` | Allowed through `PREPARING`. |

External clients must show the preview and collect consent. Above ₹2,000 or the saved budget, collect a second approval before sending `confirm_extra: true`. A changed cart or expired preview requires another review.

The REST equivalent is `POST /api/<tool_name>` with JSON, including `{}` for parameterless calls. Chat uses `POST /api/chat` and updates use `GET /api/events`.

```sh
python smoke_mcp.py https://twiggy-genie-u2ko.onrender.com
```

The [SDK smoke test](smoke_mcp.py) validates schemas and results, isolates two users, places a simulated order and cancels it. Append `--expiry` to wait five minutes and check expiry rejection instead.

## Local Setup & Running

Run commands from the repository root. Choose one startup method. [Open the app](http://127.0.0.1:8000) and check [local health](http://127.0.0.1:8000/api/health).

### Docker

```sh
docker build -t twiggy .
docker run --rm -p 8000:8000 twiggy
```

The [Dockerfile](Dockerfile) builds the frontend and serves it with FastAPI. The container's default SQLite data disappears when the container is removed.

### Python 3.12 and Node.js 24

Use [start-windows.bat](start-windows.bat) on Windows or [./start.sh](start.sh) on Linux or macOS. Both prepare `.venv` and build the frontend when `web/dist/index.html` is missing.

For a manual build, activate a Python 3.12 virtual environment and run the following commands. Repeat the frontend build after changing its source.

```sh
python -m pip install -r requirements.txt
cd web
npm ci
npm run build
cd ..
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

<details>
<summary>Hosting, Caddy, reverse proxies and embedded previews</summary>

- Follow [Render with Vercel or AWS Amplify](DEPLOY.md) for separate hosting. Use one demo worker, persistent PostgreSQL, HTTPS, long-lived responses and unbuffered event streams. Set rate and spend limits. The challenge asks for an incognito check and availability through 31 January.
- On a Docker host, point a domain at the server and allow TCP 80 and 443. Set `SITE_DOMAIN` and `DATABASE_URL` in `.env`. Run `docker compose up -d --build`. [Compose](compose.yaml) supplies the allowed host and [Caddy](Caddyfile) manages HTTPS. Managed HTTPS hosts can use the Dockerfile directly.
- For a 400 invalid host response, forward the original Host header or add the verified proxy hostname to `ALLOWED_HOSTS`. Allow the exact HTTPS preview origin if needed. Restart and test both `/` and `/api/health`. Keep host validation enabled.
- When storage is blocked in an embedded preview, login and voice settings live in memory. Reloading starts a new guest session.

</details>

## Environment Variables

Copy [.env.example](.env.example) to `.env` only for overrides. Restart after changes. Keep keys on the backend and exclude `.env` from Git. Both model keys are optional.

| Variable | Default or purpose |
| --- | --- |
| `DATABASE_URL` | Blank selects local SQLite. For Neon use a PostgreSQL URL such as `postgresql://USER:PASSWORD@HOST/DB?sslmode=require`. |
| `ALLOWED_HOSTS` | Comma-separated public hostnames without scheme, port or path. Loopback hosts work by default. |
| `ALLOWED_ORIGINS` | Optional exact extra browser origins for a separate frontend. |
| `GROQ_API_KEY` | Optional credential for `https://api.groq.com/openai/v1`. |
| `GROQ_MODEL` | `openai/gpt-oss-20b` |
| `GROQ_INPUT_USD_PER_MILLION` | Optional Groq input price. |
| `GROQ_OUTPUT_USD_PER_MILLION` | Optional Groq output price. |
| `GEMINI_API_KEY` | Optional Google Developer API key. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` |
| `INPUT_USD_PER_MILLION` | Optional Gemini input price. |
| `OUTPUT_USD_PER_MILLION` | Optional Gemini output price. |
| `SITE_DOMAIN` | Optional hostname for Caddy. Required by the supplied Compose setup. |
| `VITE_API_URL` | Static frontend build only. Example `https://your-service.onrender.com`. Never include secrets. |
| `PORT` | Hosting port. The container defaults to `8000`. |
| `RENDER_EXTERNAL_HOSTNAME` | Render-provided service hostname. |
| `CHROMIUM_PATH` | Optional browser test executable override, e.g. `/usr/bin/chromium`. |
| `RENDER_GIT_COMMIT` | Render commit SHA used for the health response's revision prefix. |

[Live health](https://twiggy-genie-u2ko.onrender.com/api/health) reports `preferred_provider`, `active_provider`, `active_model` and a classified `last_error`. The active provider can be null before inference. Check [Render diagnostics](DEPLOY.md#provider-verification-on-render) and [provider routing](ARCHITECTURE.md#provider-routing).

## Evaluation & Reproducible Tests

### Recorded results

Recorded at [70f8a79](https://github.com/amangithub01/Twiggy-Genie/commit/70f8a795a1ddb6c9115df87b5d0800cfc2e81247) using SQLite, loopback HTTP and no model keys. [Inspect the per-intent results](results.json).

| Check | Result |
| --- | ---: |
| Python regression suite | **119/119** |
| MCP tools verified through the SDK | **8/8** |
| End-to-end task success | **35/40 · 87.5%** |
| Detected constraint violations | **0** |
| Mean tool calls per task | 2.23 |
| Mean local task latency | 292 ms |
| Model API cost for the local run | USD 0 |

Latency includes follow-ups and excludes token creation. Regression tests ran on the same machine. Hosted latency and hidden evaluation scores may differ.

### Five unmatched requests

The [evaluator](evaluate.py) checks the returned items against the catalogue. A safe refusal still counts as a miss when the [intent](data/intents.json) requires a match.

| ID | City | Exact request | Catalogue gap |
| --- | --- | --- | --- |
| 5 | Pune | order 10 paneer biryanis for the office | No paneer biryani to preview. |
| 15 | Delhi | chicken biryani for two | No chicken biryani. |
| 20 | Mumbai | a dessert under 150 | No Desserts restaurant. |
| 29 | Pune | chicken biryani for two | No chicken biryani. |
| 34 | Hyderabad | a dessert under 150 | No Desserts restaurant. |

The dessert cases retained the price cap and tree nut exclusion. Separate [regressions](tests/test_flow.py) exercise high-value approval with an available dish and exclude injected text from R007. Intent 6 names an absent restaurant.

### Reproduce the baseline

Activate the virtual environment with `. .venv/bin/activate` or `.venv\Scripts\activate.bat` in Windows Command Prompt. After building the UI, start the server with a fresh SQLite file in one POSIX terminal.

```sh
GROQ_API_KEY='' GEMINI_API_KEY='' DATABASE_URL=sqlite:///audit.db python -m uvicorn main:app --port 8000
```

Run in a second activated terminal. The last command overwrites `results.json`.

```sh
python -m pytest -q
python smoke_mcp.py http://127.0.0.1:8000
python evaluate.py --url http://127.0.0.1:8000 --output results.json
```

The evaluator creates isolated guests, submits messages, inspects carts and orders, and sends required confirmations. It writes results before exiting with code `1` if any task misses. The recorded five misses produce this exit code.

<details>
<summary>Playwright checks and a separate hosted run</summary>

With the local server running and at least two featured dishes in the guest city, run the browser checks.

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/ui_smoke.py http://127.0.0.1:8000
python tests/ui_voice.py http://127.0.0.1:8000
```

- [UI smoke test](tests/ui_smoke.py) covers nine widths, keyboard focus, signup, GPS, featured dishes, cart persistence, quantity, expiry and decline.
- [Voice test](tests/ui_voice.py) simulates recognition, permission denial, the timer and stop control. It sends transcripts through the actual chat and MCP routes, declines the preview and clears the guest cart.
- Backend provider tests mock rate limits, timeouts, invalid tools and recovery. Browser and hosted runs can consume configured provider quota and create simulated orders.

```sh
python evaluate.py --url https://twiggy-genie-u2ko.onrender.com --output live-results.json
```

Unknown prices and automatic model changes can produce `null` cost. Leave unknown prices blank.

</details>

## AI Usage Log & Sources

| Stage | Codex assistance | Verification |
| --- | --- | --- |
| Initial build | Translated the brief into FastAPI, data models, MCP tools and React. | Catalogue checks, isolated API tests and an external MCP client. |
| Chat and interface | Implemented provider routing, responsive controls and browser voice features using supplied references. | Mocked provider failures, browser checks and manual microphone testing. |
| Hosted debugging | Investigated named venues, diet-constrained dinners and dessert filtering in early 31/40 and 34/40 runs. | Added direct parsing and regression cases while preserving the supplied catalogue. |
| Search safety | Refined meal ranking, location checks, non-veg filtering and budget handling. | Checked all six cities and tightened scoring so unrelated substitutes cannot satisfy a request. |
| Phone transcripts | Reproduced dessert, budget, cart duplication and confirmation errors. | [Phone regressions](tests/test_phone.py) and simulated browser dictation. |
| Documentation | Reorganized the README and architecture guide. | Checked links and Mermaid syntax against the repository. |

Codex assisted with development and debugging. Groq and Gemini are optional runtime planners. The recorded local evaluation used neither provider.

<details>
<summary>Challenge data, location and weather sources</summary>

- [India AI Open v1 archive](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) · [Dataset guide](data/README.md). JSON seeds the catalogue. CSV supports comparison. The evaluator reads the sample intents separately from the ordering path.
- [GeoNames](https://www.geonames.org/) via geonamescache and ISO subdivisions via pycountry support offline location recognition. Small towns, variant spellings and names shared with foods can be ambiguous.
- [Open-Meteo](https://open-meteo.com/) supplies temperature and precipitation using the selected city centre.

</details>

<details>
<summary>Interface references, typography and image credits</summary>

The catalogue supplies no restaurant photos. The AI-generated landing image and 46 dish illustrations are illustrative. [Dish mapping](web/src/dishes.json) assigns each base dish a tile across three local WebP grids. Portions share a tile. Restaurant cards use a menu dish.

- [Expandable tabs](https://21st.dev/@rjcuff2000/components/expandable-tabs) with Framer Motion, Lucide and usehooks-ts.
- [Dish Orbit Carousel](https://21st.dev/@kedhareswer/components/dish-orbit-carousel) with GSAP and [Outfit](web/public/orbit-outfit-OFL.txt).
- 21st references for the [split landing layout](https://21st.dev/community/sites?site=postmarkapp.com&section=01-section) and [menu](https://21st.dev/@olewandowski1/components/menu-1).

Additional illustrative photos from Unsplash include [Biryani](https://images.unsplash.com/photo-1589302168068-964664d93dc0) · [Dosa](https://images.unsplash.com/photo-1668236543090-82eba5ee5976) · [Salad](https://images.unsplash.com/photo-1512621776951-a57141f2eefd) · [Curry](https://images.unsplash.com/photo-1603894584373-5ac82b2ae398) · [Noodles](https://images.unsplash.com/photo-1612929633738-8fe44f7ec841) · [Dessert](https://images.unsplash.com/photo-1606313564200-e75d5e30476c).

</details>

[Back to top](#twiggy-genie)
