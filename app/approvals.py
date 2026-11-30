"""Human-in-the-loop: nothing touches the CRM or an inbox until a person approves it."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Approval, CrmRecord, Lead, Run, utcnow


def create_approvals(db: Session, run: Run, state: dict) -> list[Approval]:
    out = []
    if state.get("outreach"):
        out.append(Approval(run_id=run.id, action="send_email", payload=state["outreach"]))
    crm = state.get("crm")
    if crm:
        out.append(Approval(run_id=run.id, action="update_crm",
                            payload={"fields": crm["fields"], "note": crm["note"], "issues": crm["data_issues"]}))
        out.append(Approval(run_id=run.id, action="create_task", payload=crm["task"]))
    db.add_all(out)
    db.flush()
    return out


def _record(db: Session, lead_id: int) -> CrmRecord:
    rec = db.scalar(select(CrmRecord).where(CrmRecord.lead_id == lead_id))
    if not rec:
        rec = CrmRecord(lead_id=lead_id, fields={}, tasks=[], notes=[], outbox=[])
        db.add(rec)
        db.flush()
    return rec


def _execute(db: Session, ap: Approval, lead: Lead):
    rec = _record(db, lead.id)
    if ap.action == "update_crm":
        rec.fields = {**rec.fields, **ap.payload["fields"]}
        rec.notes = [*rec.notes, ap.payload["note"]]
    elif ap.action == "create_task":
        rec.tasks = [*rec.tasks, ap.payload]
    elif ap.action == "send_email":
        rec.outbox = [*rec.outbox, {"to": ap.payload["to"], "subject": ap.payload["subject"], "body": ap.payload["body"]}]
    ap.status = "executed"


def decide(db: Session, ap: Approval, approve: bool, note: str | None = None, edited: dict | None = None):
    if ap.status != "pending":
        raise ValueError(f"approval already {ap.status}")
    ap.reviewer_note, ap.decided_at = note, utcnow()
    if not approve:
        ap.status = "rejected"
    else:
        if edited:
            ap.payload = {**ap.payload, **edited}
        run = db.get(Run, ap.run_id)
        _execute(db, ap, db.get(Lead, run.lead_id))
    pending = db.scalar(select(Approval.id).where(Approval.run_id == ap.run_id, Approval.status == "pending", Approval.id != ap.id))
    if not pending:
        db.get(Run, ap.run_id).status = "completed"
    db.commit()
