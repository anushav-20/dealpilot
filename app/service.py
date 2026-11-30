from sqlalchemy.orm import Session

from .approvals import create_approvals
from .graph import build_graph
from .models import Lead, Run


def lead_dict(l: Lead) -> dict:
    return {"company": l.company, "domain": l.domain, "industry": l.industry, "employees": l.employees,
            "funding_usd": l.funding_usd, "contact_name": l.contact_name, "contact_email": l.contact_email,
            "contact_title": l.contact_title, "signals": l.signals or []}


def run_lead(db: Session, lead: Lead, overrides: dict | None = None, retries: int = 3, notifier=None) -> Run:
    run = Run(lead_id=lead.id, status="running", state={})
    db.add(run)
    db.flush()
    state = build_graph(db, run.id, retries, overrides).invoke({"lead": lead_dict(lead)})
    run.state = state
    if state.get("failed"):
        run.status = "failed"
    else:
        approvals = create_approvals(db, run, state)
        run.status = "awaiting_approval" if approvals else "completed"
        if not state["qualification"]["qualified"]:
            run.status = "awaiting_approval" if approvals else "disqualified"
    db.commit()
    if notifier and run.status == "awaiting_approval":
        try:
            notifier.notify(f"DealPilot: {lead.company} is awaiting your approval (run {run.id}, "
                            f"score {state['qualification']['score']})")
        except Exception:  # a Slack outage must never fail the run
            pass
    return run
