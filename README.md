# Twiggy Genie

Order simulated food in a web conversation or through a Streamable HTTP MCP client. The project uses the India AI Open v1 catalogue of 120 restaurants and 3,000 dishes in six cities. Guest mode works without an account or API key.

![Desktop interface](docs/desktop.png)

[Architecture and data model](ARCHITECTURE.md) · [Build plan and walkthrough](PLAN.md) · [Measured evaluation](results.json) · [Mobile screenshot](docs/mobile.png)

## Run the download

Install Python 3.12 with the Python launcher on Windows. Extract the ZIP fully. The release includes the compiled UI. The first launch downloads the Python packages from PyPI and creates a local SQLite database.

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

1. A new browser opens as a fresh guest. No shared credentials are required. Select Guest → Create account to test signup and subsequent email login. Guest orders stay in their original session.
2. Open Preferences. Select Bengaluru, vegetarian, peanut allergy and ₹500 budget. Save. Coordinates are optional.
3. Ask “Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I am vegetarian”. Expand the tool calls. Ask “make it two”. The total should rise above budget. Say “yes” twice to authorize the simulated order. Try “track order” and then “cancel last order” before dispatch.
4. Start a new chat and try “something nice” or “make it two” with an empty cart. Try “bhai 300 ke andar kuch spicy veg khana order kar do peanuts nahi”. New chat resets the dialogue, keeping any existing cart.
5. Open another browser profile for an independent cart. A group host can copy a private link. Friends open that link, select the same city, browse restaurants and use the Group add button. Chat checkout always belongs to the signed-in user. A friend cannot check out the host's cart.

### Modes and secrets

Copy `.env.example` to `.env` only when changing settings. Never commit the resulting file. Restart after changes.

| Setting | Behaviour |
| --- | --- |
| DATABASE_URL | Blank uses SQLite. For hosting use a PostgreSQL URL such as `postgresql://USER:PASSWORD@HOST/DB?sslmode=require`. |
| ALLOWED_HOSTS | Comma-separated public hostnames without scheme, path or port. localhost and 127.0.0.1 work by default. |
| ALLOWED_ORIGINS | Exact extra browser origins, if needed. Prefer a same-origin web client and an external SDK client. |
| GEMINI_API_KEY | Blank runs local rules and character-level TF-IDF. Set on the server to enable Gemini function calling on free-text search turns. Those messages go to Google. |
| GEMINI_MODEL | Choose a function-calling model enabled for the provider account. Default is gemini-2.5-flash. |
| INPUT_USD_PER_MILLION and OUTPUT_USD_PER_MILLION | Current provider prices for cost estimates. Unknown paid usage is reported as null. |

### MCP connection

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

The evaluator creates isolated guest users, streams the supplied text through Genie, inspects the cart and orders, and sends affirmative turns for required checkouts. It compares structured outcomes against the expected constraints. It exits with code 1 after writing results when any task fails. Evaluation creates simulated orders and can incur provider charges when Gemini is enabled.

### Recorded results

| Local controller with PostgreSQL, loopback HTTP | Measured |
| --- | ---: |
| End-to-end tasks passed | 35/40 (87.5%) |
| Detected constraint violations | 0 |
| Mean MCP tool calls per task | 2.23 |
| Mean task time including follow-up turns, excluding token creation | 267 ms |
| Model API cost for the full local run | USD 0 |
| Regression tests in a clean SQLite environment | 15/15 |
| External SDK smoke test | 8/8 tools |

These results apply to local mode, with test data the developer could inspect. They do not estimate a hidden score or Gemini performance. Cases 5 and 29 require biryani in Pune, case 15 requires chicken biryani in Delhi, and 20 and 34 require desserts in Mumbai and Hyderabad. The supplied catalogue has no such dishes in those cities. The runner counts missing items or required previews as failures. Genie asks before suggesting other options. It never silently ships from another city. Case 6 names an absent restaurant. A separate regression checks that the real injected description on R007 is excluded. The high-value branch is also tested with a real available dish in a separate regression.

## Feature status

- **Implemented and tested locally** — signup/login, guest tokens, user isolation, search, menus, cart changes, approvals, status simulation, cancellation, web chat, MCP transport, handling of diet and allergen labels, order recall, group contributions, time-based suggestions and weather lookup with fallback.
- **Browser-dependent** — speech input and spoken replies rely on browser support, permissions and usually HTTPS. Short Hinglish commands are supported locally. Richer language depends on the model. Voice hardware was not tested.
- **Pending external validation** — live Gemini connection, public deployment, public GitHub URL and official hidden tests. Test both URLs from outside your own machine before submission.

## Hosting

Use the Dockerfile on a host supporting long-lived HTTP responses. Set the public hostname in ALLOWED_HOSTS, configure a persistent PostgreSQL database and apply provider rate and spending limits. Use one app worker for this demo. Configure health checks at `/api/health`. Keep response buffering disabled for event streams. Run the smoke test and evaluator against the public origin. Verify in an incognito window and keep the service available through 31 January as required by the challenge.

## AI usage and sources

Codex assisted with interpreting the brief, implementing the React UI, backend, retrieval, MCP agent, guards, tests, documentation and debugging. The optional runtime planner uses Gemini. No Gemini key was used to produce the recorded results. Review each module and keep this log up to date with your own changes before signing the submission declaration.

The six challenge files come from the [official v1 archive](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip). JSON seeds the database and CSV is retained for comparison. The score runner alone reads intents.json. Dish photos are illustrative Unsplash imagery, not real restaurant listings. [Biryani](https://images.unsplash.com/photo-1589302168068-964664d93dc0) · [Dosa](https://images.unsplash.com/photo-1668236543090-82eba5ee5976) · [Salad](https://images.unsplash.com/photo-1512621776951-a57141f2eefd) · [Curry](https://images.unsplash.com/photo-1603894584373-5ac82b2ae398) · [Noodles](https://images.unsplash.com/photo-1612929633738-8fe44f7ec841) · [Dessert](https://images.unsplash.com/photo-1606313564200-e75d5e30476c). Weather data comes from [Open-Meteo](https://open-meteo.com/).
