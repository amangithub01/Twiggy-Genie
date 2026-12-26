# Deploy Twiggy Genie on Render and a static frontend

Use the same Git revision on both hosts. The URLs below are placeholders. Choose just one frontend. Check current pricing and usage limits before creating services. A free Render web service may take time to wake up and local files may disappear on redeploy.

## 1. Supabase Auth and a separate PostgreSQL database

1. In Supabase, enable email and password under **Authentication → Providers → Email**. Enable email confirmation. Copy the project URL and publishable key from the project’s Connect dialog or Settings. Twiggy only calls Supabase Auth. No Supabase SQL setup, storage bucket, database URI or service role key is needed.
2. Create a separate PostgreSQL database for Twiggy. For example, use **Neon → Connect** and copy the pooled PostgreSQL connection string with SSL enabled. Use a dedicated empty database for a fresh installation. Startup loads the challenge catalogue automatically. Existing local accounts need a deliberate migration because email alone cannot prove ownership.
3. Use the following settings on the Render backend. Replace every placeholder privately.

| Render variable | Value |
| --- | --- |
| AUTH_PROVIDER | `supabase` |
| SUPABASE_URL | `https://<project-ref>.supabase.co` |
| SUPABASE_PUBLISHABLE_KEY | `sb_publishable_...` |
| DATABASE_URL | PostgreSQL connection string from Neon or another independent provider, starting with `postgresql://` |

## 2. Render backend

1. Connect the project repository in Render. Use **New → Blueprint** with the root `render.yaml`, or **Web Service → Docker**, repository root, `./Dockerfile`, health check `/api/health`. Choose Free if available. The image also serves the built UI as a fallback.
2. Enter the four backend settings above. Missing Supabase settings on Render will disable sign-in. Guest and evaluator access can still work with a valid app database.
3. Copy the HTTPS Render origin, for example `https://your-api.onrender.com`. Check `/api/health` for `"ok":true`. Render supplies its hostname automatically. If using a custom API domain, also put that bare hostname in `ALLOWED_HOSTS`.

## 3. Frontend

Set **VITE_API_URL** to the Render origin including https, without /api or /mcp. This is public and compiled into the frontend. Rebuild when it changes. Never store secrets in VITE variables.

- **Vercel** — import the repository, choose `web` as Root Directory, select Vite and Node 24. The included web/vercel.json uses npm run build and dist.
- **AWS Amplify Hosting** — connect the repository branch at its root. Use the included amplify.yml to build web/ and publish web/dist. Set the variable in environment settings before building.

## 4. Connect the domains

Copy the stable HTTPS frontend origin without a trailing slash. On **Render**, set both `ALLOWED_ORIGINS` and `PUBLIC_BASE_URL` to this frontend origin, then redeploy Render. Use exact domains. Changing preview URLs need separate approval in ALLOWED_ORIGINS. PUBLIC_BASE_URL is a single origin where Stripe returns buyers to their browser session.

In **Supabase → Authentication → URL Configuration**, set **Site URL** to the same stable frontend URL. With the default email template, the confirmation link returns there. Twiggy clears the confirmation fragment and prompts the user to log in. The first verified login saves their current preferences to the app database. Check email delivery limits and configure custom SMTP for users outside your Supabase project team if required.

Keep GEMINI_API_KEY, STRIPE_SECRET_KEY (test only), STRIPE_WEBHOOK_SECRET and DATABASE_URL on Render only. For Stripe sandbox Checkout, register the **Render** origin plus `/api/stripe/webhook` for `checkout.session.completed`. The endpoint requires the matching signing secret. Confirm a simulated order first. See README.md for test card instructions.

## 5. Verify before submitting

Open the frontend in a private window. Sign up, follow the confirmation email, log in, change a preference, log out and verify it survives a new login. Confirm the account appears in Supabase Authentication and the profile is in the separate database. Check city selection, a menu, chat streaming, cart approval and order tracking. Run `python smoke_mcp.py https://your-api.onrender.com` against the backend. Share the frontend as the live demo and document the Render URLs for POST /api/eval/token and /mcp in the submission README. Keep both available through the judging period.
