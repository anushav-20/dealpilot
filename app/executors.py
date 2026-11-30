"""Real-world side effects, run only after a human approves. Each executor takes an injectable httpx client so it
can be tested without the network. Missing credentials simply disable the integration (the local CRM mirror
is always written)."""
import base64
from datetime import datetime, timezone
from email.message import EmailMessage

import httpx

from .config import settings

HS = "https://api.hubapi.com"


class HubSpotExecutor:
    def __init__(self, token: str, client: httpx.Client | None = None):
        self.http, self.token = client or httpx.Client(timeout=15), token

    def _req(self, method, path, **kw):
        r = self.http.request(method, HS + path, headers={"Authorization": f"Bearer {self.token}"}, **kw)
        r.raise_for_status()
        return r.json()

    def find_or_create_company(self, lead: dict) -> str:
        if lead.get("domain"):
            res = self._req("POST", "/crm/v3/objects/companies/search", json={"filterGroups": [{"filters": [
                {"propertyName": "domain", "operator": "EQ", "value": lead["domain"]}]}], "limit": 1})
            if res.get("results"):
                return str(res["results"][0]["id"])
        props = {"name": lead["company"], **({"domain": lead["domain"]} if lead.get("domain") else {})}
        return str(self._req("POST", "/crm/v3/objects/companies", json={"properties": props})["id"])

    def add_note(self, lead: dict, body: str) -> str:
        cid = self.find_or_create_company(lead)
        now = datetime.now(timezone.utc).isoformat()
        return str(self._req("POST", "/crm/v3/objects/notes", json={
            "properties": {"hs_note_body": body, "hs_timestamp": now},
            "associations": [{"to": {"id": cid}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 190}]}],
        })["id"])

    def create_task(self, lead: dict, title: str, due_in_days: int = 2) -> str:
        cid = self.find_or_create_company(lead)
        due = datetime.now(timezone.utc).timestamp() + due_in_days * 86400
        return str(self._req("POST", "/crm/v3/objects/tasks", json={
            "properties": {"hs_task_subject": title, "hs_task_status": "NOT_STARTED",
                           "hs_timestamp": datetime.fromtimestamp(due, timezone.utc).isoformat()},
            "associations": [{"to": {"id": cid}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 192}]}],
        })["id"])


class GmailExecutor:
    def __init__(self, token: str, mode: str = "draft", client: httpx.Client | None = None):
        if mode not in ("draft", "send"):
            raise ValueError("mode must be draft or send")
        self.http, self.token, self.mode = client or httpx.Client(timeout=15), token, mode

    def deliver(self, to: str, subject: str, body: str) -> str:
        msg = EmailMessage()
        msg["To"], msg["Subject"] = to, subject
        msg.set_content(body)
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        if self.mode == "send":
            url, payload = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send", {"raw": raw}
        else:
            url, payload = "https://gmail.googleapis.com/gmail/v1/users/me/drafts", {"message": {"raw": raw}}
        r = self.http.post(url, json=payload, headers={"Authorization": f"Bearer {self.token}"})
        r.raise_for_status()
        return r.json().get("id", "")


class SlackNotifier:
    def __init__(self, url: str, client: httpx.Client | None = None):
        self.http, self.url = client or httpx.Client(timeout=10), url

    def notify(self, text: str) -> None:
        self.http.post(self.url, json={"text": text}).raise_for_status()


class Executors:
    def __init__(self, hubspot: HubSpotExecutor | None = None, gmail: GmailExecutor | None = None,
                 slack: SlackNotifier | None = None):
        self.hubspot, self.gmail, self.slack = hubspot, gmail, slack


def from_settings() -> Executors:
    return Executors(
        HubSpotExecutor(settings.hubspot_token) if settings.hubspot_token else None,
        GmailExecutor(settings.gmail_access_token, settings.gmail_mode) if settings.gmail_access_token else None,
        SlackNotifier(settings.slack_webhook_url) if settings.slack_webhook_url else None)
