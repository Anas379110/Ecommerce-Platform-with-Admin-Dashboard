# Commerce foundation

The existing portfolio card sets the scope: Django and Next.js/TypeScript, PostgreSQL, a Celery/Redis invoice pipeline, Stripe payments and subscriptions, inventory and analytics, S3, and Docker. This first slice implements only the private domain transaction. No checkout endpoint, payment, cloud resource, UI, or production database is enabled.

| Requirement | Acceptance check |
| --- | --- |
| Reserve a basket at server prices | Save immutable line prices and reduce inventory; the subtotal uses integer minor units |
| Reject insufficient stock | All prior updates in the same order roll back; a later request cannot oversell |
| Reject invalid quantities | No order or stock change persists |

Run `DJANGO_SECRET_KEY=local-test-only DJANGO_SETTINGS_MODULE=backend.settings python -m django test backend.shop`. The current database is an isolated in-memory SQLite fixture only. Before exposing the flow, verify concurrent reservations and rollback against PostgreSQL, add authenticated access and customer ownership, introduce reservation expiry/idempotency, and verify webhook and worker integration with provider test data. No real payment or paid resource should be activated during development.
