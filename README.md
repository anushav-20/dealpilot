# DealPilot — Multi-Agent AI Sales Operations System

[![CI](https://github.com/anushav-20/dealpilot/actions/workflows/ci.yml/badge.svg)](https://github.com/anushav-20/dealpilot/actions/workflows/ci.yml)
![Tests](https://img.shields.io/badge/tests-8%20passing-brightgreen)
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

> **Stack:** Python 3.12 · FastAPI · LangGraph · Pydantic · SQLAlchemy 2 · PostgreSQL · Claude API · HubSpot / Gmail / Slack integration points · Celery + Redis · Prometheus · Docker · Pytest · GitHub Actions

**Two ways to run it:**

| Mode | What runs | Use it for |
| --- | --- | --- |
| **Offline mode** (default) | Agents use deterministic logic; Claude is skipped | Reviewers and tests: no keys needed |
| **Claude mode** | Agents call Claude and report real token usage and cost | Real drafts and research |

---

## Contents

- [Why I built this](#why-i-built-this)
- [Screenshots](#screenshots)
- [Features](#features)
- [How it works (diagrams)](#how-it-works)
- [Quick start](#quick-start)
- [Scripts](#scripts)
- [Project structure](#project-structure)
- [Testing](#testing)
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
| **Research agent** | Company summary, pain points and decision makers |
| **Qualification agent** | Fit score from size, industry, funding, signals and decision maker; flags missing information |
| **Outreach agent** | Personalised email draft using the most recent signal and a pain point |
| **Proposal agent** | Structured proposal sections and markdown |
| **CRM agent** | Proposed field updates, note, follow-up task and data-quality issues |
| **Orchestration** | LangGraph graph with a conditional edge: unqualified leads skip outreach and proposal |
| **Retries** | Transient errors retried; every attempt count is stored |
| **Approvals** | Approve, reject or edit each action; double decisions return 409 |
| **Evaluation** | `/evaluation`: completion rate, per-agent tokens, cost and latency, approval rate; golden-set accuracy check |

## How it works

This section explains the system with diagrams. GitHub renders them automatically.

### 1. The big picture

```mermaid
flowchart LR
    T([New lead]) --> R[Research agent]
    R --> Q[Qualification agent]
    Q --> C{Qualified?}
    C -- yes --> O[Outreach agent]
    O --> PR[Proposal agent]
    PR --> CRM[CRM agent]
    C -- no --> CRM
    CRM --> A[(Pending approvals)]
    A --> H{Human review}
    H -- approve / edit --> EX[Execute:<br/>CRM update · task · email]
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

## Scripts

| Command | Description |
| --- | --- |
| `pytest -q` | Run all tests |
| `uvicorn app.main:app --reload` | Start the API |
| `docker compose up --build` | API, worker, Postgres, Redis, Prometheus, Grafana |

## Project structure

```text
app/graph.py        # LangGraph orchestration with retry and metering
app/agents/         # Research, qualification, outreach, proposal and CRM agents
app/agents/base.py  # Result type and retry helper
app/approvals.py    # Approval creation and execution
app/service.py      # Runs a lead through the graph
app/evaluation.py   # Run statistics and golden-set evaluation
app/claude.py       # Claude wrapper with token and cost reporting
app/main.py         # FastAPI routes
tests               # Pytest suite
```

## Testing

**8 automated tests** run in CI on every push and pull request.

| Layer | Examples |
| --- | --- |
| **Full flow** | Nothing is written before approval; approving with an edit executes it; a second decision gets 409 |
| **Rejection** | Rejected actions never touch the CRM |
| **Routing** | Unqualified leads skip outreach and proposal; missing data is flagged |
| **Reliability** | Retry then success (3 attempts), permanent failure stops downstream agents |
| **Evaluation** | Run summary endpoint and golden-set accuracy |
| **Authentication** | Off by default; 401 for a missing or wrong key; `/health`, `/metrics` and docs stay public |

```bash
pytest -q
```

Tests run fully offline against in-memory SQLite. External services (Claude, HubSpot, Slack) are replaced by fakes or by the built-in fallbacks.

## Security

- No external side effect (CRM write, email) happens without a stored human approval.
- Secrets come from environment variables; none are committed.
- Agent inputs and outputs are plain JSON, so every run can be audited from the `runs` and `steps` tables.
- **API key authentication:** set `API_KEY` and every route except `/health`, `/metrics` and the docs requires an `X-API-Key` header (constant-time comparison). It is off by default for local development. In Swagger UI use the **Authorize** button.
- **Not included yet:** per-reviewer accounts (approvals are not tied to a named user), and real Gmail / HubSpot delivery (the approved actions are written to a local CRM mirror).

## Configuration

All configuration is read from environment variables in `app/config.py`. Copy `.env.example` to `.env` to start.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./dealpilot.db` | Database connection |
| `API_KEY` | _(empty)_ | Empty = no authentication; set to require the `X-API-Key` header |
| `ANTHROPIC_API_KEY` | _(empty)_ | Empty = deterministic agents |
| `CLAUDE_MODEL` | `claude-sonnet-5-5` | Model used by the agents |
| `HUBSPOT_TOKEN` | _(empty)_ | Reserved for the HubSpot executor |
| `SLACK_WEBHOOK_URL` | _(empty)_ | Reserved for approval notifications |

## Deployment

- **Docker:** `docker build -t dealpilot .` builds the API image; `docker compose up --build` starts the full stack.
- **AWS:** the same image runs on ECS Fargate or App Runner. Use RDS PostgreSQL for `DATABASE_URL` and ElastiCache Redis for `REDIS_URL`, and run the worker as a second service from the same image.
- **Monitoring:** Prometheus scrapes `/metrics` (see `monitoring/prometheus.yml`); add it as a Grafana data source.
- **CI:** `.github/workflows/ci.yml` runs the tests and builds the Docker image.

## Future improvements

1. **Real executors** for approved actions: HubSpot API, Gmail API and Slack.
2. **Pause and resume** with LangGraph checkpointing so approvals can be decided days later.
3. **Per-reviewer accounts** and per-action permissions, so each approval records who made it.
4. **LLM-as-judge evaluation** of email and proposal quality on a labelled set.
5. **Cost budgets** per run with automatic stop.
6. **Alembic migrations**.

## Further documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): layers, data flow and the main design choices
- [`docs/DECISIONS.md`](docs/DECISIONS.md): architecture decision records
- [`CONTRIBUTING.md`](CONTRIBUTING.md): workflow and pull request checklist
- [`CHANGELOG.md`](CHANGELOG.md)
