"""Local human review queue for synthetic purchasing exceptions."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys
from threading import Lock
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evidence-assistant"))
from ask import answer, field
from simulator import Simulator, SOURCE, StaleReview


@dataclass(frozen=True)
class Proposal:
    case: str
    identity: str
    action: str
    target: str
    version: int
    reason: str


ROUTES = {
    "QUANTITY": ("Receiving", "Verify received and previously billed quantities."),
    "DUPLICATE": ("Payables", "Compare this invoice with the prior supplier record."),
    "VENDOR": ("Procurement", "Check the supplier against the order and reconcile the total."),
    "Ambiguous": ("Document review", "Request one verified unit price."),
    "RESERVED": ("Reservation review", "Check the earlier draft before any release."),
}


class Workflow:
    def __init__(self):
        self.book = json.loads((SOURCE / "casebook.json").read_text(encoding="utf-8"))
        self.api = Simulator(self.book)
        self._lock = Lock()
        self._approved = {}
        for case in self.book["cases"]:
            key = case["case_id"]
            self.api.request(key, "park", key)

    def review(self, case_id):
        case = next(c for c in self.book["cases"] if c["case_id"] == case_id)
        state = self.api.snapshot()
        identity = [field(case, k) for k in ("vendor", "number", "po")]
        report = answer(self.book, state, *identity, "history")
        result = dict(report=report, proposal=None, route="No action", note="")
        if report.get("current") != "held":
            return result
        events = state["events"]
        last = next(e for e in reversed(events)
                    if e["action"] == "park" and e["target"] == case_id)
        issue = last["issues"][0].split()[0]
        result["route"], result["note"] = ROUTES.get(issue, ("Manual review", "Verify evidence."))
        if last["issues"] != ["RESERVED"]:
            return result
        quantity = int(field(case, "quantity"))
        if state["available"] >= quantity:
            action, target = "park", case_id
            reason = "Recheck this claim against the released balance."
        elif len(state["active"]) == 1:
            target, = state["active"]
            original = next(e for e in events if e["key"] == target)
            prior = next(c for c in self.book["cases"] if c["case_id"] == original["target"])
            action = "release"
            reason = (f"Only if cancellation is confirmed for {field(prior, 'vendor')}/"
                      f"{field(prior, 'number')}, release {original['before'] - original['after']} "
                      f"units [event:{original['sequence']}]. Otherwise decline.")
        else:
            return result
        result["note"] = reason
        result["proposal"] = Proposal(case_id, report["identity"], action, target,
                                      len(events), reason)
        return result

    def approve(self, proposal, reviewer, *, confirmed=False):
        if confirmed is not True or not reviewer.strip() or not isinstance(proposal, Proposal):
            raise PermissionError("Explicit approval and reviewer required")
        with self._lock:
            if self.review(proposal.case)["proposal"] != proposal:
                raise StaleReview("Proposal changed. Review again.")
            token = uuid4().hex
            self._approved[token] = (proposal, reviewer.strip())
            return token

    def execute(self, token):
        with self._lock:
            if token not in self._approved:
                raise PermissionError("Unknown or consumed approval")
            proposal, reviewer = self._approved.pop(token)
            event = self.api.request("review-" + token, proposal.action, proposal.target,
                                     expected_version=proposal.version)
            return dict(reviewer=reviewer, case=proposal.case, event=event)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", metavar="NAME", help="Review the synthetic D2 conflict")
    args = parser.parse_args()
    flow = Workflow()
    print("SIMULATION | No messages, payments or live ERP calls")
    for case in flow.book["cases"]:
        item = flow.review(case["case_id"])
        if item["report"].get("current") == "held":
            print(item["report"]["identity"], "|", item["route"], "|", item["note"])
    if args.review is None:
        return
    if not args.review.strip():
        parser.error("Reviewer name required")
    for _ in range(2):
        item = flow.review("overlapping-claim")
        proposal = item["proposal"]
        if not proposal:
            break
        print(item["report"]["answer"])
        print(proposal.reason)
        phrase = f"approve {proposal.action} {proposal.target}"
        try:
            if input(f"Type '{phrase}' to proceed or Enter to stop: ") != phrase:
                print("Stopped. This action was not approved.")
                break
        except EOFError:
            print("No input. No further action.")
            break
        try:
            token = flow.approve(proposal, args.review, confirmed=True)
            receipt = flow.execute(token)
        except StaleReview as exc:
            print(exc)
            break
        print(receipt["event"]["status"], "by", receipt["reviewer"])
    print(flow.review("overlapping-claim")["report"]["answer"])


if __name__ == "__main__":
    main()
