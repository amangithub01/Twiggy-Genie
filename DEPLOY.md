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

Keep GROQ_API_KEY, GEMINI_API_KEY, STRIPE_SECRET_KEY (test only), STRIPE_WEBHOOK_SECRET and DATABASE_URL on Render only. For Stripe sandbox Checkout, register the **Render** origin plus `/api/stripe/webhook` for `checkout.session.completed`. The endpoint requires the matching signing secret. Confirm a simulated order first. See README.md for test card instructions.

## 4. Verify before submitting

Open the frontend in a private window. Sign up, change a preference, log out and log back in. Verify the preference is still saved. Check city selection, a menu, chat streaming, cart approval and order tracking. Run `python smoke_mcp.py https://your-api.onrender.com` against the backend. Share the frontend as the live demo and document the Render URLs for POST /api/eval/token and /mcp in the submission README. Keep both available through the judging period.

## Provider verification on Render

1. Set `GROQ_API_KEY` and optionally `GEMINI_API_KEY` in the backend Environment panel. Clear old model overrides to use `openai/gpt-oss-20b` and `gemini-3.5-flash-lite`. A legacy `gemini-2.5-flash` pin on Render is treated as the new default. Set `GROQ_MODEL` or `GEMINI_MODEL` for another supported tool-calling model. Save and redeploy.
2. Check `/api/health`. The liveness check never calls either service. Each configured planner starts as `untested`. The active provider records the latest free-text routing result per worker. `last_error` can refer to an earlier turn or to the first provider on a successful fallback turn.
3. Send “Order a vegetarian dosa under 300 rupees without peanuts”. Inspect the tool trace, provider and preview. Try “make it twice the order”, then “2”, then “No thanks”. Edits and confirmation checks use rules and leave provider health intact.
4. Review the per-provider status and Render logs if a planner fails. Rotate invalid credentials, check project permissions for 403, and confirm model availability for 404. On 429 the affected provider pauses for the numeric Retry-After delay bounded to 1–300 seconds, or 30 seconds by default. Transport failures, timeouts and server errors pause it for five seconds. The next eligible request probes recovery.

Groq can switch from 20B to 120B on a missing default model. Gemini can discover a stable Flash replacement after a model-related 404 on a default or legacy model. Available replacements and successful selections are cached in memory for 15 minutes. Neither path retries a quota error on another model from the same provider. Automatic replacements can have different prices. Check the active model before interpreting costs.
