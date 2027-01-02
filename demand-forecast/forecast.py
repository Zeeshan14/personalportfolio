"""Monthly, one-step demand forecasts and a read-only replenishment preview."""
import argparse
import csv
from datetime import date
import json
from math import floor
from pathlib import Path
from statistics import mean, median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "erp-simulator"))
from simulator import SOURCE, Simulator


def following(month):
    return date(month.year + (month.month == 12), month.month % 12 + 1, 1)


def read_series(lines, sku):
    months, units = [], []
    for row in csv.DictReader(lines):
        month = date.fromisoformat(row["month"])
        amount = int(row["consumed"])
        if row["sku"] != sku or amount < 0 or month.day != 1:
            raise ValueError("Invalid item, month or quantity")
        if months and month != following(months[-1]):
            raise ValueError("Expected consecutive months")
        months.append(month)
        units.append(amount)
    if len(units) < 36:
        raise ValueError("Need two years of history and twelve evaluation months")
    return months, units


def predict(history):
    """Seasonal naive and a robust additive adjustment, both in units."""
    if len(history) < 24:
        raise ValueError("Need two complete years")
    baseline = history[-12]
    drift = median(a - b for a, b in zip(history[-12:], history[-24:-12]))
    return baseline, max(0, floor(baseline + drift + 0.5))


def metrics(rows, key):
    errors = [abs(row[key] - row["actual"]) for row in rows]
    volume = sum(row["actual"] for row in rows)
    return {"mae": round(mean(errors), 2),
            "wape": round(100 * sum(errors) / volume, 2) if volume else None}


def evaluate(months, units):
    results = []
    for i in range(len(units) - 12, len(units)):
        baseline, adjusted = predict(units[:i])
        results.append(dict(month=months[i].isoformat()[:7], actual=units[i],
                            baseline=baseline, adjusted=adjusted))
    return results


def report(api, lines, on_hand=38, buffer=12, inbound=20):
    sku = api.snapshot()["order"]["sku"]
    months, units = read_series(lines, sku)
    rows = evaluate(months, units)
    base, adjusted = predict(units)
    return dict(synthetic=True, horizon=following(months[-1]).isoformat()[:7],
                rows=rows, scores={k: metrics(rows, k) for k in ("baseline", "adjusted")},
                baseline=base,
                plan=api.preview_replenishment(sku, adjusted, on_hand, buffer, inbound))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", action="store_true")
    parser.add_argument("--on-hand", type=int, default=38)
    parser.add_argument("--buffer", type=int, default=12)
    parser.add_argument("--inbound", type=int, default=20)
    args = parser.parse_args()
    book = json.loads((SOURCE / "casebook.json").read_text(encoding="utf-8"))
    api = Simulator(book)
    try:
        with (HERE / "consumption.csv").open(encoding="utf-8") as f:
            result = report(api, f, args.on_hand, args.buffer, args.inbound)
    except ValueError as exc:
        parser.error(str(exc))
    if args.html:
        template = (HERE / "template.html").read_text(encoding="utf-8")
        print(template.replace("__DATA__", json.dumps(result).replace("<", r"\u003c")), end="")
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
