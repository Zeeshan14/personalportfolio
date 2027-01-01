# Human review for invoice exceptions

Two invoices compete for the same 20 bolts. Supplier V7’s A9 already holds the reservation. D2 cannot take those units simply because it arrived later. A reviewer must first confirm that the earlier reservation can be released, then separately decide whether to reassess D2.

## Run locally

From the repository root with Python 3.10 or later, run the queue, the interactive example or the tests. All three use the standard library and synthetic records.

```sh
python3 exception-routing/workflow.py
python3 exception-routing/workflow.py --review Demo
python3 exception-routing/test_workflow.py -v
```

The queue groups holds by responsibility. Receiving checks quantities, payables reviews duplicates, document review resolves conflicting values, procurement checks supplier mismatches, and reservation review handles overlapping claims. No messages are sent.

## Try the reservation conflict

The interactive command starts after six intake decisions. Press Enter at either prompt to decline that action. For the positive example, assume the fictional supplier has confirmed cancellation of V7/A9.

| Decision | Input | Effect |
| --- | --- | --- |
| Release the earlier reservation | `approve release matched` | Event 7 releases 20 units. D2 still has its original hold. |
| Reassess D2 | `approve park overlapping-claim` | Event 8 reserves the 20 units under a new simulated draft key. |

Declining the second action leaves the first release intact. Each process starts a new simulation. A draft proves neither posting nor payment.

## Decision boundaries

1. **Recommend.** [Workflow.review](workflow.py) passes a snapshot from one long-lived [simulator](../erp-simulator/simulator.py) to the [evidence assistant](../evidence-assistant/ask.py). The invoice identity includes vendor, number and purchase order. V8/A9 is a separate supplier mismatch.
2. **Approve.** A reviewer name and explicit confirmation are required. The workflow compares the proposal against the current recommendation, including case, identity, action, target, rationale and ledger version. It stores the approved proposal under a single-use token.
3. **Execute.** The workflow consumes the token. The simulator compares the approved event count with the current ledger length inside the lock that applies the change. Any new event invalidates the proposal, even an unrelated hold. A stale decision needs fresh review. An ordinary retry can return an old success, so only the active snapshot establishes current draft status.

The [tests](test_workflow.py) cover stale releases, stale reservations, competing writes, duplicate delivery, changed targets and the distinction between a historical response and an active reservation.

## Scope

This is a deterministic routing demonstration. Only the reservation conflict has an executable review path. The other routes offer suggested checks. No model authorizes actions. The name is a local label, with no authentication or independent cancellation verification. Approvals and events live in memory. The version check protects writers sharing the same simulator instance and assumes fixed synthetic input. A deployed service would need authenticated reviewers, durable decision records and a shared transactional store.
