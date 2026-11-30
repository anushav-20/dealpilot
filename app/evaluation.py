from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .agents.qualification import QUALIFY_THRESHOLD, score_lead
from .agents.research import research_agent
from .models import Approval, Run, Step


def summary(db: Session) -> dict:
    runs = dict(db.execute(select(Run.status, func.count()).group_by(Run.status)).all())
    total = sum(runs.values())
    per_agent = {}
    for agent, status, n, tok_in, tok_out, cost, ms in db.execute(
        select(Step.agent, Step.status, func.count(), func.sum(Step.input_tokens), func.sum(Step.output_tokens),
               func.sum(Step.cost_usd), func.avg(Step.duration_ms)).group_by(Step.agent, Step.status)):
        a = per_agent.setdefault(agent, {"ok": 0, "failed": 0, "tokens": 0, "cost_usd": 0.0, "avg_ms": 0})
        a[status] = n
        a["tokens"] += int((tok_in or 0) + (tok_out or 0))
        a["cost_usd"] = round(a["cost_usd"] + (cost or 0), 6)
        a["avg_ms"] = int(ms or 0)
    decided = dict(db.execute(select(Approval.status, func.count()).group_by(Approval.status)).all())
    acted = decided.get("executed", 0) + decided.get("rejected", 0)
    return {"runs": runs, "completion_rate": round((runs.get("completed", 0) + runs.get("awaiting_approval", 0)) / total, 3) if total else None,
            "per_agent": per_agent, "total_cost_usd": round(sum(a["cost_usd"] for a in per_agent.values()), 6),
            "human_approval_rate": round(decided.get("executed", 0) / acted, 3) if acted else None}


def load_golden(path: str = "eval/golden_leads.json") -> list[dict]:
    import json

    with open(path) as f:
        return json.load(f)


def evaluate_qualification(cases: list[dict]) -> dict:
    """cases: [{lead: {...}, expected_qualified: bool}] -> accuracy/precision/recall of the Qualification agent."""
    tp = fp = fn = tn = 0
    mismatches = []
    for c in cases:
        research = research_agent(c["lead"]).output
        score = score_lead(c["lead"], research)[0]
        pred = score >= QUALIFY_THRESHOLD
        exp = c["expected_qualified"]
        tp += pred and exp; fp += pred and not exp; fn += (not pred) and exp; tn += (not pred) and not exp
        if pred != exp:
            mismatches.append({"company": c["lead"]["company"], "score": score, "expected": exp, "predicted": pred})
    n = len(cases) or 1
    return {"accuracy": round((tp + tn) / n, 3), "precision": round(tp / (tp + fp), 3) if tp + fp else None,
            "recall": round(tp / (tp + fn), 3) if tp + fn else None, "n": len(cases),
            "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn}, "mismatches": mismatches}


if __name__ == "__main__":
    import json

    print(json.dumps(evaluate_qualification(load_golden()), indent=2))
