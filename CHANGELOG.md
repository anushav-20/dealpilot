# Changelog

## 0.1.0

- Initial release: research agent; qualification agent; outreach agent; proposal agent; crm agent, and more. See the README for the full feature list.

## 0.2.0

- Added screenshots of the running API.
- Added optional API-key authentication (`API_KEY`, `X-API-Key` header).

## 0.3.0

- Added HubSpot, Gmail (draft by default) and Slack executors that run only after approval, failed-approval retry, reviewer tracking, Pydantic-validated research output and a 24-lead evaluation set.
- Added tests for executors, the Claude path, Celery and PostgreSQL (CI job).
