# Architecture

## Overview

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

## Layers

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

## Cross-cutting choices

- **Offline-first AI:** every Claude call has a deterministic fallback, so tests and demos need no network.
- **Thin API layer:** routes validate input and call plain functions that take a SQLAlchemy `Session`; the logic is testable without HTTP.
- **Injected clients:** the database session, Claude client and HTTP clients can be swapped in tests (FastAPI dependency overrides, `_client()` hooks, `httpx.MockTransport`).
- **Observability:** Prometheus counters at `/metrics`; state changes are stored as rows (history, audit, steps, lineage or dead letters) rather than only logged.
- **CI:** the main job runs the offline suite; a `postgres` job runs the PostgreSQL tests.
