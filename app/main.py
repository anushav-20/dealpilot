from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.responses import Response

from . import evaluation
from .approvals import decide
from .executors import Executors, from_settings
from .security import require_api_key
from .db import get_db, init_db
from .models import Approval, CrmRecord, Lead, Run, Step
from .service import run_lead

RUNS = Counter("dealpilot_runs_total", "Agent runs", ["status"])


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title="DealPilot", description="Multi-agent AI sales operations", lifespan=lifespan,
              dependencies=[Depends(require_api_key)])


class LeadIn(BaseModel):
    company: str
    domain: str | None = None
    industry: str | None = None
    employees: int | None = None
    funding_usd: float | None = None
    contact_name: str | None = None
    contact_email: str | None = None
    contact_title: str | None = None
    signals: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    approve: bool
    reviewer: str | None = None
    note: str | None = None
    edited: dict | None = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/leads")
def create_lead(body: LeadIn, db: Session = Depends(get_db)):
    lead = Lead(**body.model_dump())
    db.add(lead)
    db.commit()
    return {"id": lead.id}


def get_executors() -> Executors:
    return from_settings()


@app.post("/leads/{lead_id}/run")
def trigger(lead_id: int, db: Session = Depends(get_db), ex: Executors = Depends(get_executors)):
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(404, "lead not found")
    run = run_lead(db, lead, notifier=ex.slack)
    RUNS.labels(run.status).inc()
    return {"run_id": run.id, "status": run.status, "state": run.state}


@app.get("/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db)):
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(404, "run not found")
    steps = db.scalars(select(Step).where(Step.run_id == run_id).order_by(Step.id))
    return {"id": run.id, "status": run.status, "state": run.state,
            "steps": [{"agent": s.agent, "status": s.status, "attempts": s.attempts, "tokens": s.input_tokens + s.output_tokens,
                       "cost_usd": s.cost_usd, "error": s.error} for s in steps]}


@app.get("/approvals")
def approvals(status: str = "pending", db: Session = Depends(get_db)):
    return [{"id": a.id, "run_id": a.run_id, "action": a.action, "payload": a.payload, "status": a.status,
             "reviewer": a.reviewer, "error": a.error}
            for a in db.scalars(select(Approval).where(Approval.status == status).order_by(Approval.id))]


@app.post("/approvals/{approval_id}/decision")
def decision(approval_id: int, d: Decision, db: Session = Depends(get_db), ex: Executors = Depends(get_executors)):
    ap = db.get(Approval, approval_id)
    if not ap:
        raise HTTPException(404, "approval not found")
    try:
        decide(db, ap, d.approve, d.note, d.edited, d.reviewer, ex)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return {"status": ap.status, "error": ap.error}


@app.get("/leads/{lead_id}/crm")
def crm(lead_id: int, db: Session = Depends(get_db)):
    rec = db.scalar(select(CrmRecord).where(CrmRecord.lead_id == lead_id))
    return {"fields": rec.fields, "tasks": rec.tasks, "notes": rec.notes, "outbox": rec.outbox} if rec else {}


@app.get("/evaluation")
def eval_summary(db: Session = Depends(get_db)):
    return evaluation.summary(db)
