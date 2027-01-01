# Zeeshan Mushtaq · Enterprise automation

One synthetic purchasing scenario connects five portfolio projects. Start with [Invoice Review](invoice-review/) and follow a supplier claim through the controls that decide whether a draft can be created.

![Invoice review showing three simultaneous exceptions](invoice-review/interactive-preview.png)

## How the projects connect

| Stage | What it adds | Status |
| --- | --- | --- |
| [Invoice Review](invoice-review/) | Extract invoice fields, match receipts and preserve source lines. | Working demo |
| [ERP integration simulator](erp-simulator/) | Recompute the six invoice decisions, reserve and release units, and replay requests safely using a local Python API. | Working demo |
| [Invoice evidence assistant](evidence-assistant/) | Trace holds, releases and current drafts to original invoice lines and replay events. Includes optional local model selection of a cited lead. | Working demo |
| [Human review workflow](exception-routing/) | Route five invoice holds and require separate approval to release or reserve units. Reject stale decisions under the simulator lock. | Working demo |
| Demand forecasting dashboard | Combine item and receipt history with a separate synthetic consumption series. Evaluate forecasts against a seasonal baseline and send proposed orders back to the simulator. | Planned |

## Follow one case

Purchase order P10 covers 100 bolts. Of 80 received, 60 have already been billed. Invoice B1 claims 21. [The case data](invoice-review/casebook.json) records the claim at `partial-delivery:L6`, the quantity hold, and a balance of 20 before and after review. The next valid invoice reserves all 20. A later claim then fails because the earlier draft has already reserved those units.

Run `python3 invoice-review/casebook.py` with Python 3.10+ to regenerate the JSON on standard output. The [exporter](invoice-review/casebook.py) uses the same matching logic as the dashboard. Each entry in `invoice-review/v1` carries a case ID, source references, issues, explanations, balances and an optional simulated draft. References apply to this fixture version.

Billing activity alone cannot establish demand. The forecasting stage will use consumption dates and quantities, with item IDs linking them to purchasing records. All data is synthetic. No live SAP system is connected.
