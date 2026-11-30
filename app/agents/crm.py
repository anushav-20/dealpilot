"""CRM agent: proposes record updates and detects missing/inconsistent data. Execution happens
only after human approval (see app/approvals.py)."""
from .base import AgentResult


def crm_agent(lead: dict, research: dict, qualification: dict) -> AgentResult:
    issues = [f"missing {m}" for m in qualification["missing_info"]]
    email = lead.get("contact_email")
    if email and "@" not in email:
        issues.append("contact_email is malformed")
    if lead.get("domain") and email and "@" in email and not email.split("@")[1].endswith(lead["domain"]):
        issues.append("contact email domain differs from company domain")
    return AgentResult({
        "fields": {"lead_score": qualification["score"], "qualified": qualification["qualified"],
                   "summary": research["summary"]},
        "note": f"AI research: {research['summary']} Fit: {qualification['rationale']}",
        "task": {"title": f"Follow up with {lead.get('contact_name') or lead['company']}", "due_in_days": 2},
        "data_issues": issues})
