# ERP integration simulator

What happens if a draft is saved but its confirmation never arrives? This local Python API replays the original response when a caller retries with the same request key. A new request for the same invoice gets a duplicate warning while the draft is active.

## Run the simulation

Use Python 3.10 or later from the repository root. The standard library is sufficient.

```sh
python3 erp-simulator/simulator.py
python3 erp-simulator/simulator.py --json
python3 erp-simulator/test_simulator.py
```

## Trace a reservation

| Operation | Available before | Available after | Decision |
| --- | ---: | ---: | --- |
| B1 requests 21 units | 20 | 20 | Quantity hold |
| A9 requests 20 units | 20 | 0 | Draft reserved |
| D2 requests 20 units | 0 | 0 | Reservation hold |
| Retry A9 with the same key | 0 | 0 | Original result, no new event |
| Release the A9 draft | 0 | 20 | Units available again |
| Reassess D2 with a fresh key | 20 | 0 | Draft reserved |

The table highlights selected operations. The complete run also exercises a previously billed invoice, conflicting prices and a supplier mismatch.

## Interface

[Simulator](simulator.py) reads source lines from the [synthetic casebook](../invoice-review/casebook.json) and recomputes the decisions with the [matching rules](../invoice-review/invoice_review.py). A test changes a stored decision to confirm that it cannot override the evidence.

- `request(key, "park", case_id)` evaluates a claim and reserves quantity only for an eligible draft.
- `request(key, "release", original_key)` releases an active reservation. Reusing a key for another operation raises an error.
- `snapshot()` returns order and receipt records, remaining units, active draft keys and a copy of the event history. Use this to check current state after a retry.
- `--json` emits `erp-sim/v1` with event sequence numbers, before and after balances and source references such as `partial-delivery:L6`. These identifiers link decisions back to evidence for downstream retrieval.

## Boundaries

One process, one synthetic purchase order and one thread lock protect the example. Restarting resets state. A production system would need persistent transactions and a durable request ledger. The simulator illustrates SAP-style invoice parking with a local API. It does not implement SAP protocols, connect to a live system or make payments.
