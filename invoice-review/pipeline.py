"""Offline single-item invoice intake. Only use synthetic documents."""
import argparse
from dataclasses import asdict
from decimal import Decimal
from html import escape
import json
import re
import subprocess
import sys

from invoice_review import GR, PO, Invoice, review

SAMPLE = """Invoice: A9
Vendor: V7
Purchase order: P10
SKU: BOLT
Currency: USD
Quantity: 20
Unit price: 1.25
Total: 25.00"""

EXAMPLES = {
    "Matched": SAMPLE,
    "Partial delivery": SAMPLE.replace("A9", "B1").replace("20", "21").replace("25.00", "26.25"),
    "Prior invoice": SAMPLE.replace("A9", "A8"),
    "Conflicting prices": SAMPLE.replace("A9", "C1") + "\nUnit price: 1.50",
    "Wrong vendor and total": SAMPLE.replace("V7", "V8").replace("25.00", "25.01"),
    "Overlapping claim": SAMPLE.replace("A9", "D2"),
}

LABELS = {
    "number": ("invoice", "invoice no", "invoice number"),
    "vendor": ("vendor", "supplier"),
    "po": ("purchase order", "po"),
    "sku": ("sku", "item"),
    "currency": ("currency",),
    "quantity": ("qty", "quantity"),
    "unit_cents": ("unit price",),
    "total_cents": ("total", "invoice total"),
}
KEY = {alias: key for key, names in LABELS.items() for alias in names}


def decode(data):
    if len(data) > 2_000_000:
        raise ValueError("Document exceeds 2 MB")
    if data.startswith(b"%PDF-"):
        try:
            data = subprocess.run(
                ["pdftotext", "-layout", "-enc", "UTF-8", "-", "-"],
                input=data, capture_output=True, check=True, timeout=8
            ).stdout
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError("PDF conversion failed. Check Poppler and input.") from exc
    if len(data) > 65536:
        raise ValueError("Extracted text exceeds 64 KiB")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Expected UTF-8 text or a text PDF") from exc
    if not text.strip():
        raise ValueError("No readable text. Scans require separate OCR.")
    return text


def convert(key, raw):
    if key.endswith("_cents"):
        if re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", raw):
            return int(Decimal(raw) * 100)
    elif key == "quantity":
        if re.fullmatch(r"[0-9]{1,6}", raw):
            return int(raw)
    elif re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}", raw):
        return raw.upper()
    raise ValueError(key)


def extract(text):
    values, evidence, issues = {}, [], []
    lines = {}
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        label, sep, raw = line.partition(":")
        key = KEY.get(" ".join(label.lower().split())) if sep else None
        evidence.append({"line": i, "field": key, "source": line})
        if not key:
            issues.append(f"Unsupported line {i}")
        elif key in lines:
            issues.append(f"Ambiguous {key} on lines {lines[key]} and {i}")
        else:
            lines[key] = i
            try:
                values[key] = convert(key, raw.strip())
            except ValueError:
                issues.append(f"Invalid {key} on line {i}")
    issues.extend(f"Missing {key}" for key in LABELS if key not in lines)
    return (None if issues else Invoice(**values)), evidence, issues


class MockERP:
    """Ephemeral dry run. Never connects to a live system."""

    def __init__(self):
        self.seen = {("V7", "A8")}
        self.reserved = 0

    def process(self, name, text):
        bill, evidence, issues = extract(text)
        draft = None
        available = GR.received - GR.already_billed - self.reserved
        if bill:
            issues.extend(review(PO, GR, bill, self.seen))
            if not issues and bill.quantity > available:
                issues.append("RESERVED")
            if not issues:
                self.seen.add((bill.vendor, bill.number))
                self.reserved += bill.quantity
                draft = {"action": "SIMULATED_PARK", **asdict(bill)}
        return dict(name=name, available_before=available, issues=issues,
                    evidence=evidence, draft=draft)


REASONS = {
    "QUANTITY": "Quantity must be positive and within the 20 received, unbilled units.",
    "DUPLICATE": "This supplier and invoice number already exist.",
    "RESERVED": "Earlier drafts in this batch have reserved the remaining units.",
    "PRICE": "Expected USD 1.25 per bolt.",
    "TOTAL": "Quantity multiplied by unit price differs from the stated total.",
    "VENDOR": "The purchase order belongs to V7.",
    "ITEM": "Expected item BOLT.",
    "CURRENCY": "Expected USD.",
    "ORDER": "Expected order P10.",
}


def dashboard(rows):
    ready = sum(row["draft"] is not None for row in rows)
    yield """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Invoice review | Batch evidence</title>
<style>
*{box-sizing:border-box}body{margin:auto;padding:5vw 20px;max-width:940px;background:#eff3f0;
font:16px/1.55 system-ui;color:#163830}h1{font-size:clamp(30px,5vw,48px);margin:10px 0}
header{background:#123839;color:white;padding:24px;border-radius:16px}
small,b{letter-spacing:.07em;font: bold 13px monospace}
details{margin:12px 0;background:white;padding:18px;border-radius:12px;overflow-wrap:anywhere}
summary{cursor:pointer;font-weight:650}b{display:inline-block;padding:6px 10px;
border-radius:6px;margin-right:10px;background:#cef3df;color:#12513e}
.hold{background:#ffebce;color:#783700}pre{white-space:pre-wrap;background:#eff4f3;
padding:14px;font-size:14px}li{font-family:monospace;white-space:pre-wrap}
</style><header><small>PAYABLES / OFFLINE SIMULATION</small><h1>Invoice review</h1>"""
    yield f"{len(rows)} documents · {ready} simulated drafts · {len(rows)-ready} on hold</header>"
    yield """<p>P10 · V7 · BOLT · 100 ordered at USD 1.25 each · 80 received · 60 billed.
Invoice A8 already exists. Expand a row for source evidence. No payments or postings.</p>"""
    for row in rows:
        badge = '<b class="hold">HOLD</b>' if row["issues"] else "<b>SIMULATED DRAFT</b>"
        yield f'<details><summary>{badge}{escape(row["name"])}</summary>'
        yield f'<p>Available before this document: {row["available_before"]} units</p>'
        if row["issues"]:
            yield "<strong>" + escape(" · ".join(row["issues"])) + "</strong>"
            for issue in row["issues"]:
                if issue in REASONS:
                    yield "<p>" + escape(REASONS[issue]) + "</p>"
        else:
            yield "<pre>" + escape(json.dumps(row["draft"], indent=2)) + "</pre>"
        yield "<ol>"
        for entry in row["evidence"]:
            yield f'<li value="{entry["line"]}">{escape(entry["source"])}</li>'
        yield "</ol></details>"
    yield "</html>"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stdin", action="store_true", help="Read one text invoice or PDF")
    parser.add_argument("--html", action="store_true", help="Produce an offline dashboard")
    args = parser.parse_args()
    try:
        docs = {"Input": decode(sys.stdin.buffer.read(2_000_001))} if args.stdin else EXAMPLES
    except ValueError as exc:
        parser.error(str(exc))
    erp = MockERP()
    rows = [erp.process(name, text) for name, text in docs.items()]
    print("\n".join(dashboard(rows)) if args.html else json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
