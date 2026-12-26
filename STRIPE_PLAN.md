# Twiggy Genie Stripe integration review

Stripe’s implementation planner recommended hosted web Checkout for one-time payments and a customer portal for self-service billing. The five-product roadmap below applies those recommendations to an INR food-ordering simulator. A customer membership, restaurant commission and counter sales are possible future business models. None has been enabled.

## 1. Payments for the competition demo

Keep explicit cart confirmation and the required MCP order contract. The simulator creates a receipt before payment. A separate user action opens [Stripe Checkout](https://docs.stripe.com/payments/checkout) in test mode. Never authorize a charge from a model-generated tool call.

The FastAPI server checks ownership, uses order prices in paise and sends an idempotency key. Return verification and signed webhooks check the session, order, currency, mode and total. Both new and reused checkout URLs now require the Stripe Checkout HTTPS destination. New sessions carry an application tag. A signed completion for a tagged session that has no local mapping receives HTTP 503 so Stripe can retry. An unrelated session remains ignored.

### Sandbox acceptance test

1. Open your [Stripe sandbox API keys](https://dashboard.stripe.com/test/apikeys). Follow the [README setup](README.md#stripe-test-checkout). Keep STRIPE_SECRET_KEY on the backend in an ignored .env or host secret. Set PUBLIC_BASE_URL to the exact app origin. The hosted redirect needs no browser API key. Use the same browser with storage available so the account survives the redirect.
2. Use a separate sandbox webhook destination for checkout.session.completed. Locally run `stripe listen --events checkout.session.completed --forward-to http://127.0.0.1:8000/api/stripe/webhook` with the CLI connected to the sandbox. Put its signing secret in STRIPE_WEBHOOK_SECRET. For hosting, use the public endpoint’s own signing secret. Restart the app.
3. Create a simulated order, choose Pay with Stripe and compare the INR total. Use Stripe test card 4242 4242 4242 4242 with future expiry and any three-digit CVC. Confirm one paid receipt after redirect and after webhook replay. The same order must reject a second payment.
4. On fresh orders test cancellation of the payment page and a decline with 4000 0000 0000 0002. Neither should mark the order paid. Check the Stripe events log for delivery failures and redeliver a failed event once the backend recovers. See [testing](https://docs.stripe.com/testing) and [webhooks](https://docs.stripe.com/webhooks).

### Before accepting real money

- Separate payment state from delivery. Record a pending payment attempt and its parameters before contacting Stripe. Enforce one active attempt per order in the database. Reconcile timeouts and failed webhook deliveries. The current retry response alone cannot repair a missing session mapping after a crash.
- Persist signed event IDs with a unique constraint and apply state changes transactionally. Queue fulfillment exactly once after verified payment. Treat the redirect as a status check. The simulator currently advances delivery independently.
- Expire open sessions on cancellation. Reconcile simultaneous payment and cancellation and define refunds before launch. The current flow can accept a payment on an already opened session after cancellation.
- Keep card-only sandbox testing predictable. Before enabling dynamic payment methods, handle delayed success and failure events. Keep fixed INR unless the pricing and verification model also supports currency conversion.

## 2. Billing for an optional membership

Use a signed-in customer, one recurring INR Price, subscription-mode Checkout and a [customer portal](https://docs.stripe.com/customer-management) session created for the authenticated owner. Keep food receipts separate. Reconcile invoice.paid, invoice.payment_failed and customer.subscription.updated or deleted before changing benefits. Test renewal, overdue status, cancellation and [India e-mandates](https://docs.stripe.com/india-recurring-payments?integration=subscriptions). No membership fee is assumed.

## 3. Connect for restaurant payouts

The general multi-restaurant pattern is a platform charge followed by transfers to each seller. India is absent from Stripe’s [supported regions for separate charges and transfers](https://docs.stripe.com/connect/separate-charges-and-transfers). Keep the demo payouts simulated. Confirm platform country, account eligibility and permitted funds flow with Stripe before choosing an alternative such as one restaurant per checkout. Define fee, refund, dispute and tax responsibilities. Use Stripe-managed onboarding and check capabilities before payments or transfers.

## 4. Terminal for counter sales

Check [regional availability](https://docs.stripe.com/terminal/payments/regional) for the merchant and location before sourcing hardware. Where supported, try a simulated smart reader and server-driven card_present PaymentIntent for one counter order. Lock out simultaneous online checkout. Test reader disconnects, cancellation and retries before physical deployment.

## 5. Identity for a separate verification need

Use Connect onboarding for the normal restaurant checks. Only add [Identity](https://docs.stripe.com/identity/use-cases) after confirming eligibility, a specific fraud risk, consent and retention requirements. Create VerificationSessions server-side and handle verified and requires_input events. Store only the reference and outcome. Keep identity documents out of chat, model context and logs. Use synthetic test data only.
