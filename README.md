# DealPilot — Multi-Agent AI Sales Operations System

[![CI](https://github.com/anushav-20/dealpilot/actions/workflows/ci.yml/badge.svg)](https://github.com/anushav-20/dealpilot/actions/workflows/ci.yml)
![Tests](https://img.shields.io/badge/tests-18%20total-brightgreen)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.11x-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Claude](https://img.shields.io/badge/Claude-API-D97757)

**🔗 Live demo:** none. This is a backend service. Clone it and run `pytest -q`, or start the API and open `/docs` for the interactive Swagger UI.

DealPilot is a team of specialised AI agents that do the repetitive work of a sales rep, with a human approving anything that leaves the system. It has four parts:

1. **Orchestrator:** a LangGraph state machine that routes a lead through the agents.
2. **Agents:** Research, Qualification, Outreach, Proposal and CRM, each with a typed input and output.
3. **Human approval:** emails, CRM updates and tasks wait as approvals until a person approves, edits or rejects them.
4. **Evaluation:** every step is metered for retries, tokens, cost and duration, plus an accuracy check for qualification.

> **Stack:** Python 3.12 · FastAPI · LangGraph · Pydantic · SQLAlchemy 2 · PostgreSQL · Claude API · HubSpot API · Gmail API · Slack webhooks · Celery + Redis · Prometheus · Docker · Pytest · GitHub Actions

**Two ways to run it:**

| Mode | What runs | Use it for |
| --- | --- | --- |
| **Offline mode** (default) | Agents use deterministic logic; Claude is skipped | Reviewers and tests: no keys needed |
| **Live mode** | Claude drafts and research with real token and cost tracking; HubSpot, Gmail and Slack executors after approval | Real drafts and real CRM actions |

---

## Contents

- [Why I built this](#why-i-built-this)
- [Screenshots](#screenshots)
- [Features](#features)
- [How it works (diagrams)](#how-it-works)
- [Quick start](#quick-start)
- [API reference](#api-reference)
- [Scripts](#scripts)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Verification status](#verification-status)
- [Security](#security)
- [Configuration](#configuration)
- [Deployment](#deployment)
- [Future improvements](#future-improvements)
- [Further documentation](#further-documentation)

## Why I built this

I built DealPilot to show agents that are more than a chatbot: several agents with one job each, structured state passed between them, retries, a human approval gate and measurements of cost and quality.

- **One job per agent:** easier to test, replace and measure.
- **Reliable orchestration:** failures are retried, and a permanently failed step stops the run instead of producing half-finished output.
- **Human oversight:** nothing is written to the CRM or sent as email before approval, and reviewers can edit a draft before approving.
- **Deterministic core:** the qualification score is computed by code, and Claude only explains it, so results are stable and testable.
- **Measured:** tokens, cost, retries and approval rate are all recorded.

## Screenshots

These are real screenshots of the running API: Swagger UI (`/docs`) calling the endpoints against seeded demo data (Claude is not configured, so AI fields come from the built-in fallbacks).

| API overview (Swagger UI) | Multi-agent run (LangGraph) |
| --- | --- |
| ![API overview (Swagger UI)](docs/screenshots/api-overview.webp) | ![Multi-agent run (LangGraph)](docs/screenshots/agent-run.webp) |

| Pending human approvals | Approve with an edit |
| --- | --- |
| ![Pending human approvals](docs/screenshots/pending-approvals.webp) | ![Approve with an edit](docs/screenshots/approve-edit.webp) |

| CRM record after approval | Agent evaluation: tokens, cost, completion |
| --- | --- |
| ![CRM record after approval](docs/screenshots/crm-outbox.webp) | ![Agent evaluation: tokens, cost, completion](docs/screenshots/evaluation.webp) |

## Features

| Area | What it does |
| --- | --- |
| **Research agent** | Company summary, pain points and decision makers; Claude output is **validated with Pydantic** and replaced by the heuristic when invalid |
| **Qualification agent** | Fit score from size, industry, funding, signals and decision maker; flags missing information |
| **Outreach agent** | Personalised email draft using the most recent signal and a pain point |
| **Proposal agent** | Structured proposal sections and markdown |
| **CRM agent** | Proposed field updates, note, follow-up task and data-quality issues |
| **Orchestration** | LangGraph graph with a conditional edge: unqualified leads skip outreach and proposal |
| **Retries** | Transient errors retried; attempts, duration, tokens and cost stored per step |
| **Human approval** | Approve, reject or edit each action; a double decision returns 409; the reviewer name is recorded |
| **Real executors (after approval only)** | HubSpot note and task (`app/executors.py`), Gmail **draft by default** (`GMAIL_MODE=send` to send), Slack notification when a run awaits approval. If a real call fails the approval becomes `failed`, the CRM mirror is untouched, and it can be approved again |
| **Evaluation** | `/evaluation`: completion rate, per-agent tokens, cost and latency, approval rate. `python -m app.evaluation` scores the qualification agent on 24 labelled leads (`eval/golden_leads.json`) |

## How it works

This section explains the system with diagrams. GitHub renders them automatically.

### 1. The big picture

```mermaid
flowchart LR
    T([New lead]) --> R[Research agent<br/>Pydantic-validated]
    R --> Q[Qualification agent]
    Q --> C{Qualified?}
    C -- yes --> O[Outreach agent]
    O --> PR[Proposal agent]
    PR --> CRM[CRM agent]
    C -- no --> CRM
    CRM --> A[(Pending approvals)]
    CRM -. notify .-> SL([Slack])
    A --> H{Human review}
    H -- approve / edit --> EX[Executors]
    EX --> HS[HubSpot note + task]
    EX --> GM[Gmail draft / send]
    EX --> MIR[(Local CRM mirror)]
    EX -. failure .-> F([Approval = failed<br/>can be retried])
    H -- reject --> STOP([Nothing happens])
```

The graph runs automatically up to the approval gate. Everything it wants to do is stored as an approval. Only an explicit human decision executes it.

### 2. One agent step, with retry and metering

```mermaid
sequenceDiagram
    participant G as Graph node
    participant W as run_with_retry
    participant A as Agent
    participant DB as Steps table
    G->>W: call agent
    loop up to 3 attempts
        W->>A: run
        A-->>W: result or TransientAgentError
    end
    W-->>G: result, attempts, duration
    G->>DB: agent, status, attempts, tokens, cost
    alt failed
        G-->>G: mark run failed, skip the rest
    end
```

## Quick start

Requires Python 3.12 or newer. No API keys are needed for the offline mode.

```bash
pip install -r requirements-dev.txt
pytest -q
uvicorn app.main:app --reload
curl -XPOST localhost:8000/leads -H 'content-type: application/json' \
  -d '{"company":"Acme","industry":"SaaS","employees":200,"contact_name":"Dana Reyes","contact_email":"dana@acme.com","contact_title":"CTO","signals":["hiring 12 engineers"]}'
curl -XPOST localhost:8000/leads/1/run
curl localhost:8000/approvals
curl -XPOST localhost:8000/approvals/1/decision -H 'content-type: application/json' -d '{"approve": true}'
```

Interactive API docs are served at `http://localhost:8000/docs`. To require a key, start with `API_KEY=mysecret` and send `-H 'X-API-Key: mysecret'`.

## API reference

Interactive docs: `/docs` (Swagger UI) and `/openapi.json`. Send `X-API-Key` when `API_KEY` is set.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health`, `/metrics` | Liveness and Prometheus metrics (public) |
| POST | `/leads` | Create a lead |
| POST | `/leads/{id}/run` | Run the agent graph on a lead |
| GET | `/runs/{id}` | Run state and per-step tokens, cost, attempts |
| GET | `/approvals` | Approvals (`?status=pending|executed|rejected|failed`) |
| POST | `/approvals/{id}/decision` | Approve, edit or reject (`reviewer`, `note`, `edited`) |
| GET | `/leads/{id}/crm` | The CRM mirror: fields, notes, tasks, outbox |
| GET | `/evaluation` | Completion, tokens, cost, approval rate |

```bash
curl -XPOST localhost:8000/leads -H 'content-type: application/json' \
  -d '{"company":"Acme","domain":"acme.com","industry":"SaaS","employees":200,"funding_usd":20000000,"contact_name":"Dana Reyes","contact_email":"dana@acme.com","contact_title":"CTO","signals":["hiring 12 engineers"]}'
curl -XPOST localhost:8000/leads/1/run
curl localhost:8000/approvals
curl -XPOST localhost:8000/approvals/1/decision -H 'content-type: application/json' \
  -d '{"approve": true, "reviewer": "maya", "edited": {"subject": "A better subject"}}'
python -m app.evaluation        # accuracy / precision / recall on the labelled set
```

## Scripts

| Command | Description |
| --- | --- |
| `pytest -q` | Run all tests (Postgres test skips unless `TEST_POSTGRES_URL` is set) |
| `uvicorn app.main:app --reload` | Start the API |
| `python -m app.evaluation` | Score the qualification agent on `eval/golden_leads.json` |
| `celery -A app.tasks.celery worker` | Run leads in the background |
| `docker compose up --build` | API, worker, Postgres, Redis, Prometheus, Grafana |

## Project structure

```text
app/graph.py            # LangGraph orchestration with retry and metering
app/agents/             # Research, qualification, outreach, proposal and CRM agents
app/agents/base.py      # Result type and retry helper
app/approvals.py        # Approval creation, decisions, execution and failure handling
app/executors.py        # HubSpot, Gmail and Slack executors
app/service.py          # Runs a lead through the graph
app/evaluation.py       # Run statistics and golden-set evaluation
eval/golden_leads.json  # 24 labelled leads
app/claude.py           # Claude wrapper with token and cost reporting
app/tasks.py            # Celery task
app/security.py         # API-key authentication
app/main.py             # FastAPI routes
tests                   # Pytest suite (Postgres test in `tests/test_postgres.py`)
```

## Architecture

- `app/graph.py`: LangGraph orchestration with retry and metering
- `app/agents/`: Research, qualification, outreach, proposal and CRM agents
- `app/agents/base.py`: Result type and retry helper
- `app/approvals.py`: Approval creation, decisions, execution and failure handling
- `app/executors.py`: HubSpot, Gmail and Slack executors
- `app/service.py`: Runs a lead through the graph
- `app/evaluation.py`: Run statistics and golden-set evaluation
- `eval/golden_leads.json`: 24 labelled leads
- `app/claude.py`: Claude wrapper with token and cost reporting
- `app/tasks.py`: Celery task
- `app/security.py`: API-key authentication
- `app/main.py`: FastAPI routes
- `tests`: Pytest suite (Postgres test in `tests/test_postgres.py`)

More detail, including the reasoning behind the main choices, is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/DECISIONS.md`](docs/DECISIONS.md).

## Testing

**18 automated tests**: 17 run in the main CI job, 1 needs PostgreSQL, each in its own CI job.

| Layer | What is checked |
| --- | --- |
| **Full flow** | Nothing is written before approval; approving with an edit executes it; a second decision gets 409 |
| **Rejection** | Rejected actions never touch the CRM |
| **Routing** | Unqualified leads skip outreach and proposal; missing data is flagged |
| **Reliability** | Retry then success (3 attempts); permanent failure stops downstream agents |
| **Executors** (mock HTTP transport) | HubSpot: finds or creates the company, then note and task with the right associations. Gmail: draft by default, valid RFC 822 message, send mode. Slack on awaiting approval, outage ignored |
| **Failure handling** | A 503 from Gmail makes the approval `failed`, leaves the CRM mirror untouched, and the retry succeeds |
| **Reviewer tracking** | Reviewer name stored on each decision |
| **Claude path** (fake client) | Tokens and cost recorded per step; Claude text used for outreach; invalid research JSON falls back |
| **Evaluation** | Run summary; 24-lead golden set: accuracy ≥ 0.8, recall 1.0, known mismatches pinned |
| **Celery** | The task runs a lead and returns its status |
| **Authentication** | Off by default; 401 for a missing or wrong key; public paths stay public |
| **PostgreSQL** (CI job) | Full agent run and approvals on a real PostgreSQL |

```bash
pytest -q
```

Tests run offline against in-memory SQLite. Claude is replaced by a fake client and HubSpot, Slack and Gmail by mock HTTP transports; nothing in the suite calls a real external service.

## Verification status

What has been proven, and how. Anything marked "never run" works against fakes only.

| Area | Status |
| --- | --- |
| Agents, graph, approvals, evaluation | Tests pass locally and in CI |
| Qualification accuracy | Measured on 24 labelled leads: **87.5% accuracy, 0.80 precision, 1.00 recall**. The 3 errors are false positives from off-ICP industries (FreightFlow, StyleHub, Advisors LLC). The set is small and labelled by me, so treat it as a regression check, not a benchmark |
| HubSpot and Gmail executors | Requests tested with a mock HTTP transport (including the association type ids 190 and 192 used for notes and tasks); never run against a real HubSpot or Gmail account |
| Claude API | Wiring tested with a fake client; never called with a real API key |
| PostgreSQL | Tested in the CI `postgres` job; the schema also compiles against the PostgreSQL dialect locally |

## Security

- No external side effect (CRM write, email draft or send) happens without a stored human approval.
- **API key authentication:** set `API_KEY` and every route except `/health`, `/metrics` and the docs requires an `X-API-Key` header (constant-time comparison). Off by default. Use **Authorize** in Swagger UI.
- Gmail runs in **draft** mode unless `GMAIL_MODE=send`.
- Secrets come from environment variables; none are committed.
- Agent inputs and outputs are plain JSON, so every run can be audited from the `runs`, `steps` and `approvals` tables.
- **Not included yet:** per-reviewer accounts. The reviewer is a name supplied by the caller, so it is an audit label, not proof of identity.

## Configuration

All configuration is read from environment variables in `app/config.py`. Copy `.env.example` to `.env` to start.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./dealpilot.db` | Database connection |
| `API_KEY` | _(empty)_ | Empty = no authentication |
| `ANTHROPIC_API_KEY` | _(empty)_ | Empty = deterministic agents |
| `CLAUDE_MODEL` | `claude-sonnet-5-5` | Model used by the agents |
| `HUBSPOT_TOKEN` | _(empty)_ | Enables the HubSpot executor |
| `GMAIL_ACCESS_TOKEN` | _(empty)_ | Enables the Gmail executor (OAuth2 bearer token) |
| `GMAIL_MODE` | `draft` | `draft` or `send` |
| `SLACK_WEBHOOK_URL` | _(empty)_ | Approval notifications |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker |

## Deployment

- **Docker:** `docker build -t dealpilot .` builds the API image; `docker compose up --build` starts the full stack.
- **AWS:** the same image runs on ECS Fargate or App Runner. Use RDS PostgreSQL for `DATABASE_URL` and ElastiCache Redis for `REDIS_URL`, and run the worker as a second service from the same image.
- **Monitoring:** Prometheus scrapes `/metrics` (see `monitoring/prometheus.yml`); add it as a Grafana data source.
- **CI:** `.github/workflows/ci.yml` runs the tests and builds the Docker image.

## Extending the project

- **New agent:** add a module under `app/agents/` (return the shared `Result` type from `app/agents/base.py`) and wire it into the graph in `app/graph.py`.
- **New action target:** add an executor in `app/executors.py`; it runs only after an approval is granted (`app/approvals.py`).
- **Measure a change:** add labelled leads to `eval/golden_leads.json` and re-run the evaluation in `app/evaluation.py`.

## Future improvements

1. **Pause and resume** with LangGraph checkpointing so approvals can be decided days later.
2. **Per-reviewer authentication** and per-action permissions.
3. **LLM-as-judge evaluation** of email and proposal quality on a larger labelled set.
4. **Fix the false positives** by weighting industry more heavily, then re-measure.
5. **Cost budgets** per run with automatic stop.
6. **Alembic migrations**.

## Further documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): layers, data flow and the main design choices
- [`docs/DECISIONS.md`](docs/DECISIONS.md): architecture decision records
- [`CONTRIBUTING.md`](CONTRIBUTING.md): workflow and pull request checklist
- [`CHANGELOG.md`](CHANGELOG.md)
