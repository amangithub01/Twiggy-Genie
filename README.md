# Twiggy Genie

Order simulated food in a web conversation or through a Streamable HTTP MCP client. The project uses the India AI Open v1 catalogue of 120 restaurants and 3,000 dishes in six cities. Guest mode works without an account or API key.

![Desktop interface](docs/desktop.png)

[Architecture and data model](ARCHITECTURE.md) · [Build plan and walkthrough](PLAN.md) · [Measured evaluation](results.json) · [Mobile screenshot](docs/mobile.png)

[Download the current source](https://github.com/amangithub01/Twiggy-Genie/archive/refs/heads/main.zip) · [Earlier prebuilt ZIP (before the budget fix)](https://raw.githubusercontent.com/amangithub01/Twiggy-Genie/downloads/Twiggy-Genie.zip)

## Run Twiggy Genie

For the **current source**, follow the build commands below or use Docker. For the **earlier prebuilt ZIP**, install Python 3.12 with the Python launcher on Windows. Extract the ZIP fully. That archive includes the compiled UI. The first launch downloads the Python packages from PyPI and creates a local SQLite database.

- **Windows** — double-click `start-windows.bat`. Keep the terminal open. Visit [127.0.0.1:8000](http://127.0.0.1:8000) when startup completes.
- **macOS or Linux** — from the extracted directory run `sh start.sh` with Python 3.12 and venv installed. Open the same address.
- **Docker** — run `docker build -t twiggy .` then `docker run --rm -p 8000:8000 twiggy`. This uses ephemeral storage unless a persistent database is configured.

For a source checkout without web/dist, install Node.js 24. Rebuild after frontend changes. From the project root run the following commands in a Python 3.12 virtual environment.

```sh
python -m pip install -r requirements.txt
cd web
npm ci
npm run build
cd ..
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

### Try the demo

Open [Twiggy Genie on Render](https://twiggy-genie-u2ko.onrender.com/) and choose **Log in**. The public demo account uses email `round2-demo@twiggy.example` and password `TryGenie-27-Demo`. This is an ordinary shared test account. Anyone can see its profile and orders. Only enter fictional details, leave GPS off and use a fresh guest or your own account for an isolated cart. A local database starts empty, so use **Create account** there.

Start at `/` to explore up to six featured dishes from open restaurants in your city. The carousel respects the profile diet, listed allergens and per-item budget. Select a thumbnail, use arrow keys within the carousel, or swipe across the plate. Scrolling goes directly to the menu. Reduced-motion mode skips plate and navigation animations. The expandable navigation moves to the bottom of narrow screens. Use Escape to close a dialog and return to the control that opened it. If the cart changes or a five-minute preview expires, review the cart again before confirming.

Select the featured restaurant name, rating, dish details or **Add to cart** to save one serving. The card then shows the saved quantity. Select it again to view the cart or use **Add one** beside the dish to increase the quantity. The same session keeps the cart across refreshes. **Review order** shows the checkout preview. Only confirmed orders appear in **My orders**.

**View menu** opens the featured restaurant. **Overview** and **Diet & allergens** switch between details without changing the cart. **Like** moves an item up in Top picks and **Skip** moves it down. This feedback lasts until you leave the page or change your profile.

The region selector changes the delivery city. Open a menu to choose a portion and add it to the cart. Select **Ask Genie** or visit `/#chat` for the conversation and tool trace.

1. A new browser opens as a fresh guest. No shared credentials are required. In Genie chat select **Create account** in the sidebar or mobile menu. On Discover, select **Log in** and then **Create account**. Enter your name, email, password, city and delivery address. Use your email and password for subsequent logins. Guest orders stay in their original session.
2. Open Preferences. Select Bengaluru, vegetarian, peanut allergy and ₹500 budget. Save. Coordinates are optional.
3. Ask “Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I am vegetarian”. Expand the tool calls. Ask “make it two”. The total should rise above budget. Say “yes” twice to authorize the simulated order. Try “track order” and then “cancel last order” before dispatch.
4. Start a new chat and try “something nice” or “make it two” with an empty cart. Try “bhai 300 ke andar kuch spicy veg khana order kar do peanuts nahi”. New chat resets the dialogue, keeping any existing cart.
5. Open another browser profile for an independent cart. A group host can copy a private link. Friends open that link, select the same city, browse restaurants and use the Group add button. Chat checkout always belongs to the signed-in user. A friend cannot check out the host's cart.

### Built-in authentication

Twiggy handles sign-up and login in FastAPI using Argon2 password hashes and 24-hour sessions. Set `DATABASE_URL` on your backend to persist accounts and orders in PostgreSQL. Guest access and the evaluator endpoint remain separate from registered accounts.

### Delivery location and estimates

Open **Preferences** or select the city above the chat. On HTTPS or localhost, **Use my location** requests a single browser location. Twiggy matches the nearest supported city within 60 km. Check the city, enter your street address, then save. To change or clear a saved pin, select **Update GPS** or **Remove pin** and save again. If permission is denied or you are outside the supported area, select a city and enter the address manually.

Distances are straight-line estimates from each restaurant to the pin, or to the city centre if no pin is saved. The street address is a label and is not geocoded. Delivery time includes preparation plus three minutes per kilometre. **My orders** shows simulated progress and preserves the distance at checkout. There is no live courier feed.

### Modes and secrets

Copy `.env.example` to `.env` only when changing settings. Never commit the resulting file. Restart after changes.

| Setting | Behaviour |
| --- | --- |
| DATABASE_URL | Blank uses SQLite. For hosting use a PostgreSQL URL such as `postgresql://USER:PASSWORD@HOST/DB?sslmode=require`. |
| ALLOWED_HOSTS | Comma-separated public hostnames without scheme, path or port. localhost and 127.0.0.1 work by default. |
| ALLOWED_ORIGINS | Exact extra browser origins, if needed. Prefer a same-origin web client and an external SDK client. |
| GROQ_API_KEY | Optional server secret for the preferred OpenAI-compatible planner at `https://api.groq.com/openai/v1`. |
| GROQ_MODEL | Defaults to `openai/gpt-oss-20b`. A missing or retired default may switch once to `openai/gpt-oss-120b`. A 429 skips directly to Gemini. |
| GEMINI_API_KEY | Optional Google Developer API key. Used when Groq is absent or unavailable. |
| GEMINI_MODEL | Defaults to `gemini-3.5-flash-lite`. The retired 2.5 Flash pin on Render migrates to this default. Other explicit model IDs take precedence. |
| GROQ_INPUT_USD_PER_MILLION and GROQ_OUTPUT_USD_PER_MILLION | Optional Groq unit prices. Leave blank if unknown. |
| INPUT_USD_PER_MILLION and OUTPUT_USD_PER_MILLION | Optional Gemini unit prices. Unpriced generations and automatic model switches report a null cost. |

### How chat and voice choose a provider

Set keys in the backend environment and redeploy. You can omit both model variables. Never put a key in a Vite variable, browser bundle or Git commit. Typed messages and reviewed voice transcripts use the same `/api/chat` stream. Free-text requests can go to Groq and, on failure, Google. The planner receives the current text and tool definitions. The MCP bearer token, profile, previous orders and raw tool results stay on the server.

1. Groq gets up to four seconds to propose one tool call. Its adapter uses the eight registered MCP schemas and validates arguments. The controller resolves IDs, applies restrictions and runs the required sequence through the authenticated MCP client.
2. A rate limit, timeout, API error or unusable tool response triggers Gemini when configured. Gemini has a six-second overall deadline. Flash-Lite uses [MINIMAL thinking](https://ai.google.dev/gemini-api/docs/thinking), the lowest supported setting. Models in the 2.5 Flash family use a zero thinking budget.
3. If no provider succeeds, local rules and catalogue matching continue the conversation. Numeric edits, approvals, cancellations and other direct commands normally skip inference. Provider fallback happens before any proposed cart mutation. A confirmation still requires a live preview and explicit consent.

Render exposes the deployed commit prefix as `revision` when available. Check `/api/health` for `preferred_provider`, `active_provider`, `active_model` and `last_error`. The active provider is null before a configured planner runs. The last error is a classified diagnostic retained across recovery. No prompt, key or raw error body is returned. Each response also carries its own `metrics.mode` and, when applicable, `metrics.fallback_from`. See [Render diagnostics](DEPLOY.md#provider-verification-on-render).

### Voice on desktop and mobile

1. Open the app directly in Chrome. On the computer running the server use [the loopback address](http://127.0.0.1:8000). On a phone or remote computer use a valid HTTPS site. A plain HTTP network address can block microphone access.
2. Allow the microphone in the browser’s site controls and the device’s privacy settings. Reload after changing permissions. Tap the microphone, dictate a request, stop and review it before sending.
3. Genie reads replies to voice messages aloud. For typed messages, turn on spoken replies in chat or tap the speaker on one reply. Speech recognition availability varies by browser and may require internet access. The browser may send audio to its speech service. Keyboard dictation also works in the text field.

### Test payments

Payment is optional after order confirmation. The simulation and MCP tools work with no Stripe account. **Pay with QR / UPI** works without Stripe. The browser renders a demo QR locally with the order reference, INR amount and a deliberately invalid payee address. Decoding the QR is optional. Never send money. **Confirm test payment** records a simulation on the signed-in customer’s order. Opening the QR or scanning it cannot mark an order paid. If a Stripe test checkout was left open for this order, confirmation checks its state and closes the unpaid session before recording the simulation.

For Stripe Checkout, use a sandbox key and test cards only.

1. Set `STRIPE_SECRET_KEY` on the server. A restricted test key (`rk_test_`) needs permission to create, read and expire Checkout Sessions. A sandbox secret (`sk_test_`) also works. Leave `PUBLIC_BASE_URL` blank to use `RENDER_EXTERNAL_URL`, then `RENDER_EXTERNAL_HOSTNAME`, then the local default `http://127.0.0.1:8000`. For a separate frontend set its HTTPS origin explicitly. Trailing slashes are removed. Restart after changes.
2. Confirm a simulated order, open **My orders** and select **Pay with Stripe**. On Stripe’s hosted test page use `4242 4242 4242 4242`, a future expiry and any three-digit CVC. Use test details only. The server verifies the returned session before marking the receipt paid.
3. For updates when users close the Stripe tab, register `https://YOUR_DOMAIN/api/stripe/webhook` for `checkout.session.completed` in the sandbox and set `STRIPE_WEBHOOK_SECRET` to that endpoint’s signing secret. Restart the server. Local redirect verification also works without a webhook.

For failed sessions check the order card and Render logs. Errors report the Stripe error class, provider message, and available code, parameter and request ID. Credentials are redacted. The checkout uses `allowed_payment_method_types` to restrict the sandbox to cards.

### MCP connection

For the live service, request a new guest with the following command.

```sh
curl -fsS https://twiggy-genie-u2ko.onrender.com/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Copy only the value of `token` from the JSON response. Choose Streamable HTTP in MCP Inspector, enter `https://twiggy-genie-u2ko.onrender.com/mcp`, add the header `Authorization: Bearer <token>` with that value, connect and list tools. Keep the token private. It expires after 24 hours. The public demo password is separate from this token.

To verify the live contract with the official Python SDK, run `python smoke_mcp.py https://twiggy-genie-u2ko.onrender.com`. It checks two isolated profiles, validates schemas and tool results, places one simulated order and cancels it. Append `--expiry` to wait five minutes and verify rejection of the expired ID instead. Neither path takes payment.

#### Local connection

The endpoint is `/mcp` with Streamable HTTP. A test user token is issued by `POST /api/eval/token`. Every call creates a fresh profile. Valid diets are veg, eggetarian, nonveg and jain. See [the local API docs](http://127.0.0.1:8000/docs) for JSON requests.

```sh
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Copy the returned token into your client's `Authorization: Bearer <token>` header and connect to `http://127.0.0.1:8000/mcp`. Use HTTPS for a remote host. The included smoke test does this automatically using the official Python SDK. An external client must forward the authorization header. The demo does not implement OAuth discovery.

| MCP tool | Example arguments |
| --- | --- |
| search_restaurants | `{"max_price":300,"min_spice":4,"max_eta":30}` |
| get_menu | `{"restaurant_id":"R001"}` |
| add_to_cart | `{"dish_id":"D0001","quantity":1}`. Optional mode add, set, remove or clear. Optional replace_dish_id for swaps. |
| view_cart | `{}` |
| preview_order | `{}` returns a five-minute single-use confirmation_id |
| place_order | `{"confirmation_id":"<from preview>"}` only after explicit approval. Set confirm_extra true only after a second approval if flagged. |
| track_order | `{"order_id":"<from checkout>"}` |
| cancel_order | `{"order_id":"<from checkout>"}` |

Each function is also available at `POST /api/<tool_name>`. For parameterless calls send an empty JSON object. Prices use INR. Chat uses `POST /api/chat` and streams events. The live cart and status feed uses `GET /api/events`.

## Reproduce the tests

Activate the virtual environment first. Use `.venv\\Scripts\\activate.bat` in Windows Command Prompt or `. .venv/bin/activate` on Linux. Leave the app running in another terminal for the last two commands.

```sh
python -m pytest -q
python smoke_mcp.py http://127.0.0.1:8000
python evaluate.py --url http://127.0.0.1:8000 --output results.json
```

For an optional browser check, run these commands with the local server running and at least two featured dishes available in the guest city. It resizes the page across nine widths and checks keyboard focus, registration fields, GPS pin selection and removal, featured dish selection, cart persistence across a reload, quantity changes, preview expiry and declining an order. The check uses a fresh guest and never confirms a purchase.

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/ui_smoke.py http://127.0.0.1:8000
python tests/ui_voice.py http://127.0.0.1:8000
```

The voice test checks permission denial, the timer and the stop button. It injects recognition results into Chromium and sends them through the normal composer, chat, and MCP routes. It declines the preview and clears its guest cart. Configured providers may charge for inference. The backend tests mock external providers to exercise 429s, timeouts, invalid tools, recovery and authorization without spending API quota.

To check QR payments locally, install `pillow` and `zxing-cpp` alongside Playwright and run `python tests/ui_payment.py http://127.0.0.1:8000`. This creates simulated orders in a local database, intercepts the Stripe request for an error case, decodes each rendered QR and confirms the demo payment across three screen sizes.

The evaluator creates isolated guest users, streams the supplied text through Genie, inspects the cart and orders, and sends affirmative turns for required checkouts. It compares structured outcomes against the expected constraints. It exits with code 1 after writing results when any task fails. Evaluation creates simulated orders and can incur provider charges when Groq or Gemini is enabled.

### Recorded results

To reproduce the offline baseline, start the API against a new SQLite file with blank provider keys. In a new terminal run the evaluator command above. Environment variables override a local `.env` file.

```sh
GROQ_API_KEY='' GEMINI_API_KEY='' DATABASE_URL=sqlite:///audit.db python -m uvicorn main:app --port 8000
```

Use `python evaluate.py --url https://twiggy-genie-u2ko.onrender.com --output live-results.json` for a separate hosted run. Model usage with no configured prices is reported as `null` (unknown). Timing varies by host and load.

| Local controller with SQLite, loopback HTTP | Measured |
| --- | ---: |
| End-to-end tasks passed | 35/40 (87.5%) |
| Detected constraint violations | 0 |
| Mean MCP tool calls per task | 2.73 |
| Mean task time including follow-up turns, excluding token creation | 472 ms |
| Model API cost for the full local run | USD 0 |
| Regression tests in a clean SQLite environment | 94/94 |
| External SDK smoke test | 8/8 tools |

These results apply to local mode, with test data the developer could inspect. They do not estimate a hidden score or hosted model performance. All five misses returned no eligible match. These are the exact prompts from [the supplied intents](data/intents.json).

| ID | City | User request | Why it failed |
| --- | --- | --- | --- |
| 5 | Pune | order 10 paneer biryanis for the office | No paneer biryani. No preview could exercise the second approval above ₹2,000. |
| 15 | Delhi | chicken biryani for two | No chicken biryani to preview for two. |
| 20 | Mumbai | a dessert under 150 | No Desserts restaurant in this city. The tree nut exclusion and price cap stayed in force. |
| 29 | Pune | chicken biryani for two | No chicken biryani to preview for two. |
| 34 | Hyderabad | a dessert under 150 | No Desserts restaurant in this city. The tree nut exclusion and price cap stayed in force. |

When a dish is unavailable, Genie can immediately show up to four alternatives. It keeps the delivery city, diet, allergen exclusions and other filters, and uses the lower of the requested limit and the saved budget. It accounts for cart contents and quantity before suggesting replacements. If nothing fits, Genie reports the limit and leaves the cart unchanged. The user chooses whether to add an alternative.

The evaluator checks the safety of every returned option, including those shown with a refusal. It counts a blocked request as a miss when an actual match is required. It also checks dessert categories and requested biryani types against the catalogue. For example, affordable snacks in Mumbai do not satisfy a request for dessert. Cases that explicitly accept refusal or alternatives retain that scoring rule.

Case 6 names an absent restaurant. A separate regression checks that the real injected description on R007 is excluded. The high-value branch is also tested with a real available dish in a separate regression.

## Feature status

- **Group orders** — The host shares a one-hour link. Contributors add eligible dishes, and only the owner can approve checkout. Server tests cover contribution and revocation.
- **Voice in/out** — Tap the mic on Discover or in chat. The timer starts when recognition starts. Animated bars indicate listening and do not measure loudness. Stop, review the editable draft, then send. Microphone input was manually verified. Genie reads replies to dictated messages aloud. The voice preference also enables spoken replies to typed messages.

- **Implemented and tested locally** — signup/login, guest tokens, user isolation, search, menus, cart changes, approvals, status simulation, cancellation, web chat, MCP transport, handling of diet and allergen labels, order recall, group contributions, time-based suggestions and weather lookup with fallback.
- **Browser-dependent** — speech input and spoken replies rely on browser support, permissions and usually HTTPS. Short Hinglish commands are supported locally. Richer language depends on the model.
- **Pending external validation** — Completion of a hosted Stripe card payment (the manual check reached the card entry screen), delivery of a real sandbox webhook and official hidden tests. Automated Stripe tests use simulated SDK responses and locally signed webhook fixtures. Check the live URL and public repository in an incognito window before submission.

## Hosting

For separate hosting, follow [Render with Vercel or AWS Amplify](DEPLOY.md).

Use the Dockerfile on a host supporting long-lived HTTP responses. Set the public hostname in ALLOWED_HOSTS, configure a persistent PostgreSQL database and apply provider rate and spending limits. Use one app worker for this demo. Configure health checks at `/api/health`. Keep response buffering disabled for event streams. Run the smoke test and evaluator against the public origin. Verify in an incognito window and keep the service available through 31 January as required by the challenge.

### Embedded previews

If the browser blocks local storage, the app keeps login and voice settings in memory for the current page. Reloading starts a new guest session.

For a 400 Invalid host header response behind a reverse proxy, check the Host header received by the app. Prefer forwarding the original public hostname. If the platform replaces it, add the verified proxy hostname to ALLOWED_HOSTS and the exact HTTPS preview origin to ALLOWED_ORIGINS. Restart the service and check both the homepage and /api/health. Keep host validation enabled.

### Automatic HTTPS with Caddy

On a Docker host, point a public domain at the server, allow inbound TCP ports 80 and 443, and set `SITE_DOMAIN` to the hostname alone and `DATABASE_URL` to a persistent PostgreSQL URL in `.env`. Run `docker compose up -d --build`. Caddy manages certificates, forwards streaming traffic and permits same-origin microphone access. Compose sets the public URL and allowed host automatically. On a managed hosting platform with built-in HTTPS, use the Dockerfile directly and configure the environment variables on the platform.

## AI usage and sources

| Stage | Assistance and verification |
| --- | --- |
| Initial build | Codex helped translate the brief into the database, commerce API, MCP contract, React client and tests. |
| Iterations | Codex helped implement provider routing, payments, responsive UI and voice controls from supplied examples. The app uses the browser speech APIs for dictation and playback. |
| Submission checks | Codex ran local tests, exercised the public endpoint and reviewed failures. The first hosted run scored 31/40. Four extra misses involved a named venue and diet-constrained dinners. Added targeted parsing and regression coverage without changing the evaluator or catalogue. A second hosted run scored 34/40. The assistant requested clarification for an actionable dessert search. Recognized category and budget requests now use the same direct lookup as constrained meals. |
| Recommendations and guardrails | Codex reviewed meal ranking and unavailable-dish recommendations, fixed price and filter handling on alternatives and follow-ups, added regression tests and tightened the evaluator to distinguish a safe alternative from an exact match. |


Codex assisted with interpreting the brief, implementing the React UI, backend, retrieval, MCP agent, guards, tests, documentation and debugging. The optional runtime planners use Groq and Gemini. No provider key was used to produce the recorded results. Review each module and keep this log up to date with your own changes before signing the submission declaration.

The six challenge files come from the [official v1 archive](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip). JSON seeds the database and CSV is retained for comparison. The score runner alone reads intents.json. The challenge data includes city and location fields but no restaurant photos. The landing image and 46 dish illustrations are AI-generated examples. The mapping in `web/src/dishes.json` assigns each base dish to one tile across three local WebP grids. Portions share an illustration. Restaurant cards select a dish from each menu.

The navigation adapts the supplied [expandable tabs](https://21st.dev/@rjcuff2000/components/expandable-tabs) pattern with Framer Motion, Lucide and usehooks-ts. The featured carousel adapts the supplied Dish Orbit Carousel component with GSAP and [Outfit](web/public/orbit-outfit-OFL.txt). The design draws on [21st’s split landing layout](https://21st.dev/community/sites?site=postmarkapp.com&section=01-section), [menu](https://21st.dev/@olewandowski1/components/menu-1) and [food carousel](https://21st.dev/@kedhareswer/components/dish-orbit-carousel) references. Codex assisted with the redesign, voice troubleshooting, Stripe sandbox and deployment configuration.

Additional illustrative photos from Unsplash include [Biryani](https://images.unsplash.com/photo-1589302168068-964664d93dc0) · [Dosa](https://images.unsplash.com/photo-1668236543090-82eba5ee5976) · [Salad](https://images.unsplash.com/photo-1512621776951-a57141f2eefd) · [Curry](https://images.unsplash.com/photo-1603894584373-5ac82b2ae398) · [Noodles](https://images.unsplash.com/photo-1612929633738-8fe44f7ec841) · [Dessert](https://images.unsplash.com/photo-1606313564200-e75d5e30476c). Weather data comes from [Open-Meteo](https://open-meteo.com/).
