# Deploy Twiggy Genie on Render and a static frontend

Use the same Git revision on both hosts. The URLs below are placeholders. Choose just one frontend. Check current pricing and usage limits before creating services. A free Render web service may take time to wake up and local files may disappear on redeploy.

## 1. Render backend

1. Connect the project repository in Render. Use **New → Blueprint** with the root `render.yaml`, or **Web Service → Docker**, repository root, `./Dockerfile`, health check `/api/health`. Choose Free if available. The image also serves the built UI as a fallback.
2. Supply `DATABASE_URL` privately. For Supabase, use the **Connect → Session pooler** PostgreSQL URI with the encoded database password and SSL enabled. Use a dedicated database for this demo. Do not use a Supabase API key or the project HTTP URL. Startup creates and seeds the tables.
3. Copy the HTTPS Render origin, for example `https://your-api.onrender.com`. Check `/api/health` for `"ok":true`. Render supplies its hostname automatically. If using a custom API domain, also put that bare hostname in `ALLOWED_HOSTS`.

## 2. Frontend

Set **VITE_API_URL** to the Render origin including https, without /api or /mcp. This is public and compiled into the frontend. Rebuild when it changes. Never store secrets in VITE variables.

- **Vercel** — import the repository, choose `web` as Root Directory, select Vite and Node 24. The included web/vercel.json uses npm run build and dist.
- **AWS Amplify Hosting** — connect the repository branch at its root. Use the included amplify.yml to build web/ and publish web/dist. Set the variable in environment settings before building.

## 3. Connect the domains

Copy the stable HTTPS frontend origin without a trailing slash. On **Render**, set both `ALLOWED_ORIGINS` and `PUBLIC_BASE_URL` to this frontend origin, then redeploy Render. Use exact domains. Changing preview URLs need separate approval in ALLOWED_ORIGINS. PUBLIC_BASE_URL is a single origin where Stripe returns buyers to their browser session.

Keep GEMINI_API_KEY, STRIPE_SECRET_KEY (test only), STRIPE_WEBHOOK_SECRET and DATABASE_URL on Render only. For Stripe sandbox Checkout, register the **Render** origin plus `/api/stripe/webhook` for `checkout.session.completed`. The endpoint requires the matching signing secret. Confirm a simulated order first. See README.md for test card instructions.

## 4. Verify before submitting

Open the frontend in a private window. Check city selection, a menu, chat streaming, cart approval and order tracking. Run `python smoke_mcp.py https://your-api.onrender.com` against the backend. Share the frontend as the live demo and document the Render URLs for POST /api/eval/token and /mcp in the submission README. Keep both available through the judging period.
