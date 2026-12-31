# Invoice evidence assistant

**Why was D2 held if it now has a draft?** The invoice requested 20 bolts after A9 had reserved all 20 available units. Releasing A9 allowed D2 to be reassessed. Both decisions are valid at different points in the simulated ledger.

| Replay event | Evidence | Available after |
| --- | --- | ---: |
| 2 | A9 reserves 20 units under `matched` | 0 |
| 6 | D2 requests 20 units at `overlapping-claim:L6` and receives a `RESERVED` hold | 0 |
| 7 | The simulator releases `matched` | 20 |
| 8 | A fresh request parks D2 under `retry-1` | 0 |

## Try the same invoice at two points in time

From the repository root, use Python 3.10 or later. The default path runs offline with the standard library.

```sh
python3 evidence-assistant/ask.py initial V7 D2 P10
python3 evidence-assistant/ask.py current V7 D2 P10
python3 evidence-assistant/ask.py history V7 D2 P10 --json
python3 evidence-assistant/ask.py paid V7 D2 P10
python3 evidence-assistant/test_ask.py -v
```

Arguments are the question type, vendor, invoice number and order. Use `initial`, `current`, `history`, `posted` or `paid`. The last two return `abstained` because the ledger has no posting or payment records. In JSON, check `status` before using an answer. The `current` field is populated only for current and history questions.

## How evidence is selected

1. [The lookup](ask.py) matches the three identifiers against original [casebook](../invoice-review/casebook.json) lines. V7/A9 was released. V8/A9 remains on hold for supplier and total mismatches.
2. Each invocation runs the [simulator](../erp-simulator/simulator.py) from scratch. The first matching park event establishes the original decision. The active request keys and latest matching events establish current state. An idempotent retry can return the original success after release without creating another draft.
3. The answer links source lines, replay events and a small synthetic policy dictionary. Look up each bracketed reference in `sources`. Unknown identities, missing events and unsupported settlement questions produce an abstention.

## Optional local model

The default response uses deterministic lookup and sentence templates. With a compatible local GGUF text model and `llama-cpp-python` installed, add `--model /path/to/model.gguf` to generate an extractive lead from the retrieved answer. The model runs locally and receives only the supported answer. The program accepts one exact cited sentence and discards other output. The complete evidence stays visible. Abstentions bypass the model.

Tests exercise the model boundary with a stub. No model weights are bundled or required, and the checks make no claim about model quality. The demo handles the six synthetic cases and fixed question types only. It cannot change ERP state or establish real-world settlement.
