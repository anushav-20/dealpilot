# Architecture

## Overview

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

## Layers

- `app/graph.py`: LangGraph orchestration with retry and metering
- `app/agents/`: Research, qualification, outreach, proposal and CRM agents
- `app/agents/base.py`: Result type and retry helper
- `app/approvals.py`: Approval creation and execution
- `app/service.py`: Runs a lead through the graph
- `app/evaluation.py`: Run statistics and golden-set evaluation
- `app/claude.py`: Claude wrapper with token and cost reporting
- `app/main.py`: FastAPI routes
- `tests`: Pytest suite

## Cross-cutting choices

- **Offline-first AI:** every Claude call has a deterministic fallback, so tests and demos need no network.
- **Thin API layer:** routes validate input and call plain functions that take a SQLAlchemy `Session`; the logic is testable without HTTP.
- **Dependency overrides in tests:** the database session (and external clients) are swapped through FastAPI dependencies.
- **Observability:** Prometheus counters at `/metrics`; state changes are stored as rows (history, audit or step tables) rather than only logged.
