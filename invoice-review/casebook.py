"""Generate a versioned, synthetic handoff from the live matching rules."""
from dataclasses import asdict
import json

from pipeline import EXAMPLES, GR, PO, REASONS, MockERP


def build():
    erp = MockERP()
    cases = []
    for name, text in EXAMPLES.items():
        result = erp.process(name, text)
        case_id = name.lower().replace(" ", "-")
        for item in result["evidence"]:
            item["ref"] = f"{case_id}:L{item['line']}"
        cases.append({
            "case_id": case_id,
            "state": "held" if result["issues"] else "simulated_draft",
            "available_after": GR.received - GR.already_billed - erp.reserved,
            "explanations": [REASONS.get(issue, issue) for issue in result["issues"]],
            **result,
        })
    return {"schema": "invoice-review/v1", "synthetic": True,
            "order": asdict(PO), "receipt": asdict(GR), "cases": cases}


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
