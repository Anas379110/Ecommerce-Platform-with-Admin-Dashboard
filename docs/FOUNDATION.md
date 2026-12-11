# Commerce foundation

The existing portfolio card sets the scope: Django and Next.js/TypeScript, PostgreSQL, a Celery/Redis invoice pipeline, Stripe payments and subscriptions, inventory and analytics, S3, and Docker. This first slice implements only the private domain transaction. No checkout endpoint, payment, cloud resource, UI, or production database is enabled.

| Requirement | Acceptance check |
| --- | --- |
| Reserve a basket at server prices | Save immutable line prices and reduce inventory; the subtotal uses integer minor units |
| Reject insufficient stock | All prior updates in the same order roll back; a later request cannot oversell |
| Reject invalid quantities | No order or stock change persists |
| Release an unpaid reservation | Retried or concurrent releases restore stock once and preserve order lines |

Run `DJANGO_SECRET_KEY=local-test-only DJANGO_SETTINGS_MODULE=backend.settings python -m django test backend.shop`. The default fixture is in-memory SQLite. Run the same suite with SHOP_TEST_POSTGRES_SOCKET set to a dedicated local PostgreSQL Unix socket to exercise the extra concurrency test. Two requests for the last unit must yield one reservation, one refusal, and final stock zero. Before exposing the flow, add authenticated access and customer ownership, introduce timed expiry and checkout idempotency, and verify webhook and worker integration with provider test data. The internal manual release does not capture or refund a payment. No real payment or paid resource should be activated during development.
