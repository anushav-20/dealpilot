"""Human-in-the-loop: nothing touches the CRM or an inbox until a person approves it."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .executors import Executors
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


def _external(ap: Approval, lead: Lead, ex: Executors):
    """Side effects on real systems. Raises on failure so the approval can be retried."""
    ld = {"company": lead.company, "domain": lead.domain}
    if ap.action == "update_crm" and ex.hubspot:
        ex.hubspot.add_note(ld, ap.payload["note"])
    elif ap.action == "create_task" and ex.hubspot:
        ex.hubspot.create_task(ld, ap.payload["title"], ap.payload.get("due_in_days", 2))
    elif ap.action == "send_email" and ex.gmail:
        if not ap.payload.get("to"):
            raise ValueError("lead has no contact email")
        ex.gmail.deliver(ap.payload["to"], ap.payload["subject"], ap.payload["body"])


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


def decide(db: Session, ap: Approval, approve: bool, note: str | None = None, edited: dict | None = None,
           reviewer: str | None = None, executors: Executors | None = None):
    if ap.status not in ("pending", "failed"):  # a failed execution can be approved again
        raise ValueError(f"approval already {ap.status}")
    ap.reviewer_note, ap.reviewer, ap.decided_at = note, reviewer, utcnow()
    if not approve:
        ap.status = "rejected"
    else:
        if edited:
            ap.payload = {**ap.payload, **edited}
        run = db.get(Run, ap.run_id)
        lead = db.get(Lead, run.lead_id)
        try:
            _external(ap, lead, executors or Executors())
        except Exception as e:  # nothing is marked executed if the real system refused
            ap.status, ap.error = "failed", f"{type(e).__name__}: {e}"
            db.commit()
            return
        ap.error = None
        _execute(db, ap, lead)
    unresolved = db.scalar(select(Approval.id).where(Approval.run_id == ap.run_id, Approval.status.in_(("pending", "failed")), Approval.id != ap.id))
    if not unresolved:
        db.get(Run, ap.run_id).status = "completed"
    db.commit()
