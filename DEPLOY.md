# Deploy Twiggy Genie on Render and a static frontend

Use the same Git revision on both hosts. The URLs below are placeholders. Choose just one frontend. Check current pricing and usage limits before creating services. A free Render web service may take time to wake up and local files may disappear on redeploy.

## 1. Render backend

1. Connect the project repository in Render. Use **New → Blueprint** with the root `render.yaml`, or **Web Service → Docker**, repository root, `./Dockerfile`, health check `/api/health`. Choose Free if available. The image also serves the built UI as a fallback.
2. Set `DATABASE_URL` privately on Render to a persistent PostgreSQL connection string. For example, use **Neon → Connect** and copy the pooled `postgresql://` URL with SSL enabled. Use a dedicated database for this demo. Startup creates the tables and seeds the catalogue. Render's local filesystem is temporary.
3. Copy the HTTPS Render origin, for example `https://your-api.onrender.com`. Check `/api/health` for `"ok":true`. Render supplies its hostname automatically. If using a custom API domain, also put that bare hostname in `ALLOWED_HOSTS`.

Twiggy handles signup and login directly in FastAPI. The same database stores accounts, Argon2 password hashes, session token digests and commerce data. No external authentication service or separate authentication keys are required. Signup signs the user in immediately. Email ownership verification and password reset are outside this demo.

## 2. Frontend

Set **VITE_API_URL** to the Render origin including https, without /api or /mcp. This is public and compiled into the frontend. Rebuild when it changes. Never store secrets in VITE variables.

- **Vercel** — import the repository, choose `web` as Root Directory, select Vite and Node 24. The included web/vercel.json uses npm run build and dist.
- **AWS Amplify Hosting** — connect the repository branch at its root. Use the included amplify.yml to build web/ and publish web/dist. Set the variable in environment settings before building.

## 3. Connect the domains

Copy the stable HTTPS frontend origin without a trailing slash. On **Render**, set both `ALLOWED_ORIGINS` and `PUBLIC_BASE_URL` to this frontend origin, then redeploy Render. Use exact domains. Changing preview URLs need separate approval in ALLOWED_ORIGINS. PUBLIC_BASE_URL is a single origin where Stripe returns buyers to their browser session.

Keep GEMINI_API_KEY, STRIPE_SECRET_KEY (test only), STRIPE_WEBHOOK_SECRET and DATABASE_URL on Render only. For Stripe sandbox Checkout, register the **Render** origin plus `/api/stripe/webhook` for `checkout.session.completed`. The endpoint requires the matching signing secret. Confirm a simulated order first. See README.md for test card instructions.

## 4. Verify before submitting

Open the frontend in a private window. Sign up, change a preference, log out and log back in. Verify the preference is still saved. Check city selection, a menu, chat streaming, cart approval and order tracking. Run `python smoke_mcp.py https://your-api.onrender.com` against the backend. Share the frontend as the live demo and document the Render URLs for POST /api/eval/token and /mcp in the submission README. Keep both available through the judging period.

## Gemini verification on Render

Set `GEMINI_API_KEY` as a server secret on the backend and `GEMINI_MODEL` to `gemini-2.5-flash` or another function-calling model available to that key. Save and deploy. The Docker image reads the environment at runtime. Do not use a Vite variable for the key.

1. Check `/health` or `/api/health`. The `ok` field reports service liveness. The nested `gemini.status` starts as `untested` when configured or `disabled` when the key is missing. Health checks never contact Google.
2. In Genie ask “Find a spicy vegetarian meal under ₹300”. A successful planner call reports `metrics.mode=gemini` and the model. Recheck health for `ready` or `error`. Each worker remembers its most recent planner attempt until restart. A cart edit or approval uses `rules` and leaves the last planner result intact.
3. If the reply reports `local fallback`, find `Gemini planner fallback` in Render Logs. The log includes the HTTP status, classified reason and safe diagnostic codes where available. Keys, raw responses and prompts are excluded. A failed call does not disable later attempts.
4. Add one dish, ask “make it twice the order”, then “2”. The first message doubles the current quantity and the second sets it to two. Each edit replaces the previous preview. Decline with “No thanks” to finish the check without ordering.

| Reason | What to check |
| --- | --- |
| `missing_api_key`, `invalid_api_key`, `api_key_expired`, `api_key_reported_leaked` | Set a fresh active Gemini Developer API key in Render. Revoke exposed credentials. |
| `api_disabled`, `api_key_restricted`, `permission_denied`, `unsupported_region` | Check the Google project, Generative Language API access, server key restrictions and supported service region. |
| `invalid_model_name`, `model_not_found_or_unsupported` | Check the identifier and generateContent support for this key. On a 404 the server looks up Google’s model catalogue and caches compatible Flash names in `gemini.available_flash_models` for 15 minutes. A listed model still needs access and usable quota. |
| `quota_limit_zero`, `daily_quota_exceeded`, `minute_rate_limit`, `quota_or_rate_limit` | Check model quota, project billing and rate limits in AI Studio. |
| `timeout`, `transport_error`, `provider_unavailable` | Check network connectivity or provider availability. |
| `tool_schema_rejected`, `invalid_plan`, `missing_or_invalid_tool_call` | Inspect the log detail and verify function-calling support and argument types. |

### Stable Flash replacement

When `gemini-2.5-flash` returns a model-related HTTP 404, Genie prefers `gemini-3.6-flash` when Google lists it for generateContent. This model returned a valid meal plan on Render. Other numbered stable Flash models are tried in descending version order. It tries at most three alternative IDs, continuing only on another 404. Preview, rolling, Lite and Pro models are excluded. An authentication, quota or server error stops the sequence. The selected route is cached for 15 minutes per process. The planner allows a 32-second read timeout within the evaluator’s 45-second request window. A replacement that times out, returns a server error or rejects the model configuration enters a five-minute cooldown on that worker. Genie finishes that turn locally and skips the timed-out model on the next search. Set another explicit model name to pin it.

Health reports the configured `model`, the `attempted_model`, the successful `active_model` and any `model_switch_reason`. A successful replacement reports `gemini` in chat metrics with the actual model. Cost stays unknown for a different model because configured unit prices may differ.
