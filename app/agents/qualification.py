from ..claude import ask_json
from .base import AgentResult

QUALIFY_THRESHOLD = 50


def score_lead(lead: dict, research: dict) -> tuple[int, list[str], list[str]]:
    score, why, missing = 0, [], []
    n = lead.get("employees")
    if n is None:
        missing.append("employees")
    elif 50 <= n <= 2000:
        score += 25; why.append(f"{n} employees fits ICP")
    if lead.get("industry") is None:
        missing.append("industry")
    elif lead["industry"].lower() in {"saas", "software", "fintech", "healthtech", "ecommerce"}:
        score += 20; why.append(f"{lead['industry']} is a target industry")
    f = lead.get("funding_usd")
    if f and f >= 5e6:
        score += 20; why.append(f"${f / 1e6:.0f}M raised")
    sig = len(lead.get("signals", []))
    if sig:
        score += min(sig * 8, 20); why.append(f"{sig} recent buying signals")
    if any(d.get("is_decision_maker") for d in research.get("decision_makers", [])):
        score += 15; why.append("decision maker identified")
    elif not lead.get("contact_email"):
        missing.append("contact_email")
    return min(score, 100), why, missing


def qualification_agent(lead: dict, research: dict) -> AgentResult:
    # Deterministic scoring is the source of truth; Claude only contributes a rationale.
    score, why, missing = score_lead(lead, research)
    rationale, usage = ask_json("Explain a lead score in one sentence. Key: rationale.",
                                f"lead={lead} score={score} reasons={why}")
    return AgentResult({"score": score, "qualified": score >= QUALIFY_THRESHOLD, "reasons": why,
                        "missing_info": missing,
                        "rationale": (rationale or {}).get("rationale") or "; ".join(why) or "Insufficient fit signals"},
                       usage["input_tokens"], usage["output_tokens"])
