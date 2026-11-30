# Architecture decision records

## ADR 1: Claude with deterministic fallbacks

**Decision:** call Claude only when `ANTHROPIC_API_KEY` is set; otherwise use rule-based logic.
**Why:** tests are fast and repeatable, reviewers can run the project with no keys, and an API outage degrades quality instead of breaking the system.
**Trade-off:** two code paths per AI feature; the fallback is simpler than the model.

## ADR 2: SQLite by default, PostgreSQL in Docker

**Decision:** SQLAlchemy 2 with `DATABASE_URL`; SQLite locally and in tests, PostgreSQL in Compose and production.
**Why:** zero-setup development and tests.
**Trade-off:** schema is created with `create_all`; a production system should use Alembic migrations.

## ADR 3: Business logic in plain functions

**Decision:** FastAPI routes stay thin; logic takes a `Session` and returns plain data.
**Why:** it can be unit-tested directly and reused from Celery tasks, flows and scripts.

## ADR 4: Approval before side effects, executors after

**Decision:** agents only propose actions; `decide()` runs the executors (HubSpot, Gmail, Slack) after approval, and only marks an approval `executed` when the real call succeeded.
**Why:** an AI draft must never reach a customer or the CRM unreviewed, and a failed call must not be recorded as done.
**Trade-off:** a failed approval needs another decision to retry.

## ADR 5: Gmail drafts by default

**Decision:** `GMAIL_MODE=draft` unless set to `send`.
**Why:** the safest default for generated outreach.

## ADR 6: Small labelled evaluation set, reported honestly

**Decision:** 24 labelled leads in `eval/golden_leads.json`, scored by `python -m app.evaluation`; known mismatches are pinned in a test.
**Why:** a regression check for the qualification rules.
**Trade-off:** too small and labelled by one person to be a benchmark.
