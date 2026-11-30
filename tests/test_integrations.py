import base64
import json
from email import message_from_bytes
from types import SimpleNamespace

import httpx
import pytest

from app import claude
from app.config import settings
from app.evaluation import evaluate_qualification, load_golden
from app.executors import Executors, GmailExecutor, HubSpotExecutor, SlackNotifier
from app.main import app, get_executors
from app.models import Lead, Step
from app.service import run_lead

GOOD = {"company": "Acme", "domain": "acme.com", "industry": "SaaS", "employees": 200, "funding_usd": 20e6,
        "contact_name": "Dana Reyes", "contact_email": "dana@acme.com", "contact_title": "CTO", "signals": ["hiring 12 engineers"]}


def mock(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_hubspot_executor_finds_company_then_creates_note_and_task():
    calls = []

    def handler(req):
        calls.append((req.method, req.url.path, json.loads(req.content) if req.content else None))
        assert req.headers["authorization"] == "Bearer tok"
        if req.url.path.endswith("/search"):
            return httpx.Response(200, json={"results": [{"id": "77"}]})
        return httpx.Response(201, json={"id": "n1"})

    hs = HubSpotExecutor("tok", mock(handler))
    hs.add_note({"company": "Acme", "domain": "acme.com"}, "AI research note")
    hs.create_task({"company": "Acme", "domain": "acme.com"}, "Follow up", 2)
    note = next(c for c in calls if c[1] == "/crm/v3/objects/notes")[2]
    task = next(c for c in calls if c[1] == "/crm/v3/objects/tasks")[2]
    assert note["properties"]["hs_note_body"] == "AI research note" and note["associations"][0]["to"]["id"] == "77"
    assert task["properties"]["hs_task_subject"] == "Follow up" and task["associations"][0]["types"][0]["associationTypeId"] == 192
    # unknown company is created instead
    calls.clear()
    hs2 = HubSpotExecutor("tok", mock(lambda r: httpx.Response(200, json={"results": []}) if r.url.path.endswith("/search") else httpx.Response(201, json={"id": "88"})))
    assert hs2.find_or_create_company({"company": "New Co", "domain": "new.co"}) == "88"


def test_gmail_defaults_to_draft_and_builds_a_valid_message():
    seen = {}

    def handler(req):
        seen["url"], seen["body"] = str(req.url), json.loads(req.content)
        return httpx.Response(200, json={"id": "d1"})

    assert GmailExecutor("tok", client=mock(handler)).deliver("dana@acme.com", "Hello", "Body text") == "d1"
    assert seen["url"].endswith("/users/me/drafts")
    msg = message_from_bytes(base64.urlsafe_b64decode(seen["body"]["message"]["raw"]))
    assert msg["To"] == "dana@acme.com" and msg["Subject"] == "Hello" and "Body text" in msg.get_payload()
    GmailExecutor("tok", "send", mock(handler)).deliver("a@b.co", "s", "b")
    assert seen["url"].endswith("/users/me/messages/send") and "raw" in seen["body"]
    with pytest.raises(ValueError):
        GmailExecutor("tok", "yolo")


def _flow(client, executors):
    app.dependency_overrides[get_executors] = lambda: executors
    lid = client.post("/leads", json={k: v for k, v in GOOD.items()}).json()["id"]
    client.post(f"/leads/{lid}/run")
    return lid, {a["action"]: a for a in client.get("/approvals").json()}


def test_approval_triggers_real_executors_and_records_reviewer(client):
    seen = []

    def hs(req):
        seen.append(("hubspot", req.url.path))
        return httpx.Response(200, json={"results": [{"id": "1"}]}) if req.url.path.endswith("/search") else httpx.Response(201, json={"id": "9"})

    def gm(req):
        seen.append(("gmail", req.url.path))
        return httpx.Response(200, json={"id": "d"})

    ex = Executors(HubSpotExecutor("t", mock(hs)), GmailExecutor("t", client=mock(gm)))
    lid, ap = _flow(client, ex)
    for action in ("send_email", "update_crm", "create_task"):
        r = client.post(f"/approvals/{ap[action]['id']}/decision", json={"approve": True, "reviewer": "maya@corp.com"}).json()
        assert r["status"] == "executed", r
    assert ("gmail", "/gmail/v1/users/me/drafts") in seen and ("hubspot", "/crm/v3/objects/notes") in seen
    assert {a["reviewer"] for a in client.get("/approvals", params={"status": "executed"}).json()} == {"maya@corp.com"}
    assert client.get(f"/leads/{lid}/crm").json()["outbox"]


def test_failed_external_call_is_not_marked_executed_and_can_be_retried(client):
    state = {"fail": True}

    def gm(req):
        return httpx.Response(503) if state["fail"] else httpx.Response(200, json={"id": "d"})

    lid, ap = _flow(client, Executors(gmail=GmailExecutor("t", client=mock(gm))))
    aid = ap["send_email"]["id"]
    r = client.post(f"/approvals/{aid}/decision", json={"approve": True}).json()
    assert r["status"] == "failed" and "503" in r["error"]
    assert client.get(f"/leads/{lid}/crm").json() == {}  # mirror untouched
    state["fail"] = False
    assert client.post(f"/approvals/{aid}/decision", json={"approve": True}).json()["status"] == "executed"


def test_slack_notified_when_run_awaits_approval_and_outage_is_ignored(db):
    posts = []
    lead = Lead(**{k: v for k, v in GOOD.items() if k != "contact_name" or True})
    db.add(lead); db.commit()
    run_lead(db, lead, notifier=SlackNotifier("https://hooks.slack.test/x", mock(lambda r: posts.append(json.loads(r.content)) or httpx.Response(200))))
    assert "Acme" in posts[0]["text"] and "awaiting your approval" in posts[0]["text"]
    run = run_lead(db, lead, notifier=SlackNotifier("https://hooks.slack.test/x", mock(lambda r: httpx.Response(500))))
    assert run.status == "awaiting_approval"


class FakeAnthropic:
    def __init__(self):
        self.calls = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls.append(kw["system"])
        sysm = kw["system"]
        if "research analyst" in sysm:
            text = '{"summary": "Acme builds analytics.", "pain_points": ["slow onboarding"], "decision_makers": [{"name": "Dana Reyes", "title": "CTO"}]}'
        elif "Explain a lead score" in sysm:
            text = '{"rationale": "Strong ICP fit."}'
        else:
            text = "Hi Dana, Claude-written email."
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], usage=SimpleNamespace(input_tokens=1000, output_tokens=200))


def test_claude_path_records_tokens_and_cost_per_step(db, monkeypatch):
    fake = FakeAnthropic()
    monkeypatch.setattr(settings, "anthropic_api_key", "k")
    monkeypatch.setattr(claude, "_client", lambda: fake)
    lead = Lead(**GOOD); db.add(lead); db.commit()
    run = run_lead(db, lead)
    assert run.state["research"]["summary"] == "Acme builds analytics." and run.state["outreach"]["body"].startswith("Hi Dana, Claude")
    assert run.state["qualification"]["rationale"] == "Strong ICP fit."
    steps = {s.agent: s for s in db.query(Step).filter_by(run_id=run.id)}
    assert steps["research"].input_tokens == 1000 and steps["research"].cost_usd == pytest.approx(0.006)
    assert steps["crm"].cost_usd == 0  # the CRM agent makes no model call


def test_invalid_claude_research_output_falls_back(db, monkeypatch):
    fake = FakeAnthropic()
    fake._create = lambda **kw: SimpleNamespace(content=[SimpleNamespace(type="text", text='{"summary": "", "pain_points": "x"}')],
                                                usage=SimpleNamespace(input_tokens=5, output_tokens=5))
    fake.messages = SimpleNamespace(create=fake._create)
    monkeypatch.setattr(settings, "anthropic_api_key", "k")
    monkeypatch.setattr(claude, "_client", lambda: fake)
    lead = Lead(**GOOD); db.add(lead); db.commit()
    assert run_lead(db, lead).state["research"]["summary"].startswith("Acme (SaaS")


def test_golden_set_accuracy_is_measured_and_above_threshold():
    r = evaluate_qualification(load_golden())
    assert r["n"] == 24 and r["accuracy"] >= 0.8 and r["recall"] == 1.0
    assert {m["company"] for m in r["mismatches"]} == {"FreightFlow", "StyleHub", "Advisors LLC"}  # known: off-ICP industries


def test_celery_task_runs_a_lead(db, monkeypatch):
    from app import tasks
    lead = Lead(**GOOD); db.add(lead); db.commit()

    class Ctx:
        def __enter__(s): return db
        def __exit__(s, *a): return False

    monkeypatch.setattr(tasks, "SessionLocal", lambda: Ctx())
    assert tasks.run_lead_task.run(lead.id)["status"] == "awaiting_approval"
