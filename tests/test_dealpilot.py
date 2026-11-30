from app.agents.base import AgentResult, TransientAgentError
from app.evaluation import evaluate_qualification
from app.models import Lead, Step
from app.service import run_lead

GOOD = {"company": "Acme", "domain": "acme.com", "industry": "SaaS", "employees": 200, "funding_usd": 20e6,
        "contact_name": "Dana Reyes", "contact_email": "dana@acme.com", "contact_title": "CTO",
        "signals": ["hiring 12 engineers", "raised Series B"]}
BAD = {"company": "Tiny", "employees": 2}


def _lead(client, body):
    return client.post("/leads", json=body).json()["id"]


def test_full_flow_waits_for_human_approval_then_executes(client):
    lid = _lead(client, GOOD)
    run = client.post(f"/leads/{lid}/run").json()
    assert run["status"] == "awaiting_approval"
    assert client.get(f"/leads/{lid}/crm").json() == {}  # nothing touched before approval
    pend = client.get("/approvals").json()
    assert {a["action"] for a in pend} == {"send_email", "update_crm", "create_task"}
    for a in pend:
        body = {"approve": True}
        if a["action"] == "send_email":
            body["edited"] = {"subject": "Edited subject"}
        assert client.post(f"/approvals/{a['id']}/decision", json=body).json()["status"] == "executed"
    crm = client.get(f"/leads/{lid}/crm").json()
    assert crm["outbox"][0]["subject"] == "Edited subject" and crm["tasks"] and crm["fields"]["qualified"] is True
    assert client.get(f"/runs/{run['run_id']}").json()["status"] == "completed"
    # double-decision is rejected
    assert client.post(f"/approvals/{pend[0]['id']}/decision", json={"approve": True}).status_code == 409


def test_rejection_prevents_crm_write(client):
    lid = _lead(client, GOOD)
    client.post(f"/leads/{lid}/run")
    for a in client.get("/approvals").json():
        client.post(f"/approvals/{a['id']}/decision", json={"approve": False, "note": "no"})
    assert client.get(f"/leads/{lid}/crm").json() == {}


def test_unqualified_lead_skips_outreach_and_proposal(client):
    lid = _lead(client, BAD)
    run = client.post(f"/leads/{lid}/run").json()
    assert "outreach" not in run["state"] and "proposal" not in run["state"]
    assert run["state"]["qualification"]["qualified"] is False
    assert {a["action"] for a in client.get("/approvals").json()} == {"update_crm", "create_task"}
    assert run["state"]["crm"]["data_issues"]  # flags missing info


def test_retry_then_success_and_permanent_failure(db):
    lead = Lead(company="Flaky", employees=100, industry="saas")
    db.add(lead); db.commit()
    calls = {"n": 0}

    def flaky(lead_d):
        calls["n"] += 1
        if calls["n"] < 3:
            raise TransientAgentError("rate limited")
        return AgentResult({"summary": "ok", "pain_points": [], "decision_makers": []})

    run = run_lead(db, lead, overrides={"research": flaky})
    step = db.query(Step).filter_by(run_id=run.id, agent="research").one()
    assert step.status == "ok" and step.attempts == 3

    def boom(lead_d):
        raise TransientAgentError("down")

    run2 = run_lead(db, lead, overrides={"research": boom})
    assert run2.status == "failed" and "gave up" in run2.state["failed"]
    assert db.query(Step).filter_by(run_id=run2.id).count() == 1  # downstream agents skipped


def test_evaluation_endpoints_and_golden_set(client):
    lid = _lead(client, GOOD)
    client.post(f"/leads/{lid}/run")
    ev = client.get("/evaluation").json()
    assert ev["runs"]["awaiting_approval"] == 1 and ev["per_agent"]["research"]["ok"] == 1
    g = evaluate_qualification([{"lead": GOOD, "expected_qualified": True}, {"lead": BAD, "expected_qualified": False}])
    assert g["accuracy"] == 1.0
