"""Local purchase-to-pay simulation. Only the bundled synthetic cases are accepted."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from threading import Lock

SOURCE = Path(__file__).resolve().parents[1] / "invoice-review"
sys.path.insert(0, str(SOURCE))
from pipeline import PO, GR, extract, review


class StaleReview(ValueError):
    """The reviewed ledger version is no longer current."""


class Simulator:
    def __init__(self, book):
        if (book.get("schema") != "invoice-review/v1" or book.get("synthetic") is not True
                or book["order"] != vars(PO) or book["receipt"] != vars(GR)):
            raise ValueError("Expected the synthetic P10 casebook")
        self.cases = {c["case_id"]: deepcopy(c["evidence"]) for c in book["cases"]}
        self._lock = Lock()
        self._active = {}
        self._requests = {}
        self._events = []

    def _balance(self):
        return GR.received - GR.already_billed - sum(b.quantity for b in self._active.values())

    def snapshot(self):
        with self._lock:
            return dict(order=vars(PO).copy(), receipt=vars(GR).copy(),
                        available=self._balance(), active=list(self._active),
                        events=deepcopy(self._events))

    def preview_replenishment(self, sku, forecast, on_hand, buffer, inbound):
        """Read-only planning scenario. Physical stock is independent of invoice holds."""
        state = self.snapshot()
        order, receipt = state["order"], state["receipt"]
        if sku != order["sku"] or sku != receipt["sku"]:
            raise ValueError("Unknown item")
        if any(type(n) is not int or n < 0 for n in (forecast, on_hand, buffer, inbound)):
            raise ValueError("Expected non-negative whole units")
        outstanding = order["ordered"] - receipt["received"]
        if inbound > outstanding:
            raise ValueError("Expected arrivals exceed outstanding units")
        units = max(0, forecast + buffer - on_hand - inbound)
        return dict(sku=sku, po=order["po"], outstanding=outstanding, inbound=inbound,
                    forecast=forecast, on_hand=on_hand, buffer=buffer, proposed=units,
                    status="review_required" if units else "no_shortfall")

    def request(self, key, action, target, *, expected_version=None):
        """Return the original decision for a retry, even after later state changes."""
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Request key required")
        with self._lock:
            # Conditional writes must never replay an old success as a fresh action.
            if expected_version is not None:
                if expected_version != len(self._events) or key in self._requests:
                    raise StaleReview("Review the latest snapshot before executing")
            if key in self._requests:
                event = self._requests[key]
                if (event["action"], event["target"]) != (action, target):
                    raise ValueError("Request key already used for another operation")
                return deepcopy(event)
            before = self._balance()
            issues, refs = [], []
            if action == "park":
                lines = self.cases[target]
                refs = [e["ref"] for e in lines]
                bill, _, issues = extract("\n".join(e["source"] for e in lines))
                if bill:
                    seen = {("V7", "A8")} | {(b.vendor, b.number) for b in self._active.values()}
                    issues.extend(review(PO, GR, bill, seen))
                    if not issues and bill.quantity > before:
                        issues.append("RESERVED")
                    if not issues:
                        self._active[key] = bill
                status = "held" if issues else "simulated_draft"
            elif action == "release":
                if target not in self._active:
                    raise ValueError("No active draft for that request")
                del self._active[target]
                status = "released"
            else:
                raise ValueError("Unknown action")
            event = dict(sequence=len(self._events) + 1, key=key, action=action,
                         target=target, status=status, issues=issues,
                         before=before, after=self._balance(), evidence=refs)
            self._events.append(event)
            self._requests[key] = event
            return deepcopy(event)


def replay(book):
    api = Simulator(book)
    for case in book["cases"]:
        cid = case["case_id"]
        api.request(cid, "park", cid)
    api.request("matched", "park", "matched")  # response lost, same request retried
    api.request("cancel-1", "release", "matched")
    api.request("retry-1", "park", "overlapping-claim")
    return {"schema": "erp-sim/v1", "synthetic": True, **api.snapshot()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = replay(json.loads((SOURCE / "casebook.json").read_text(encoding="utf-8")))
    if args.json:
        print(json.dumps(result, indent=2))
        return
    print("P10 / BOLT    |    SIMULATION    |    units available")
    for e in result["events"]:
        reason = ", ".join(e["issues"]) or e["status"]
        print(f"{e['sequence']:2}  {e['action']:7} {e['target']:24} "
              f"{e['before']:2} -> {e['after']:2}   {reason}")


if __name__ == "__main__":
    main()
