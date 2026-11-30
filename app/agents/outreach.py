from ..claude import ask
from .base import AgentResult


def outreach_agent(lead: dict, research: dict, qualification: dict) -> AgentResult:
    dm = next((d for d in research.get("decision_makers", []) if d.get("name")), None)
    name = (dm or {}).get("name") or lead.get("contact_name")
    pain = research.get("pain_points", ["your growth plans"])[0]
    hook = lead["signals"][0] if lead.get("signals") else f"what {lead['company']} is building"
    subject = f"{lead['company']}: {pain.lower()[:50]}"
    fallback = (f"Hi {name.split()[0] if name else 'there'},\n\nI noticed {hook}. Teams like yours often struggle with "
                f"{pain.lower()}. We help with exactly that. Open to a quick call this week?\n\nBest")
    text, usage = ask("Write a concise (<90 words) personalised B2B cold email. No placeholders.",
                      f"Lead: {lead}\nResearch: {research}\nFit: {qualification['reasons']}")
    return AgentResult({"to": lead.get("contact_email"), "subject": subject, "body": text or fallback,
                        "strategy": "Lead with the most recent signal, then one pain point; single call-to-action."},
                       usage["input_tokens"], usage["output_tokens"])
