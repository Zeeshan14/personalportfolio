"""Three-way matching for single-line purchase orders. Python 3.10+."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Order:
    po: str
    vendor: str
    sku: str
    currency: str
    ordered: int
    unit_cents: int


@dataclass(frozen=True)
class Receipt:
    po: str
    sku: str
    received: int
    already_billed: int


@dataclass(frozen=True)
class Invoice:
    number: str
    po: str
    vendor: str
    sku: str
    currency: str
    quantity: int
    unit_cents: int
    total_cents: int


def review(order, receipt, invoice, seen=frozenset()):
    """Return every exception. Empty means eligible for human approval."""
    issues = []
    if not invoice.number.strip():
        issues.append("MISSING_NUMBER")
    if (invoice.vendor, invoice.number.strip().upper()) in seen:
        issues.append("DUPLICATE")
    if not order.po == receipt.po == invoice.po:
        issues.append("ORDER")
    if not order.sku == receipt.sku == invoice.sku:
        issues.append("ITEM")
    if order.vendor != invoice.vendor:
        issues.append("VENDOR")
    if order.currency != invoice.currency:
        issues.append("CURRENCY")
    if not 0 <= receipt.already_billed <= receipt.received <= order.ordered:
        issues.append("RECEIPT")
    if not 0 < invoice.quantity <= receipt.received - receipt.already_billed:
        issues.append("QUANTITY")
    if invoice.unit_cents != order.unit_cents or invoice.unit_cents <= 0:
        issues.append("PRICE")
    if invoice.total_cents != invoice.quantity * invoice.unit_cents:
        issues.append("TOTAL")
    return issues


PO = Order("P10", "V7", "BOLT", "USD", 100, 125)
GR = Receipt("P10", "BOLT", 80, 60)
BILL = Invoice("A9", "P10", "V7", "BOLT", "USD", 20, 125, 2500)


class TestReview(unittest.TestCase):
    def test_exact_balance(self):
        self.assertEqual(review(PO, GR, BILL), [])

    def test_partial_billing(self):
        bill = replace(BILL, quantity=21, total_cents=2625)
        self.assertEqual(review(PO, GR, bill), ["QUANTITY"])

    def test_repeat(self):
        bill = replace(BILL, number=" a9 ")
        self.assertEqual(review(PO, GR, bill, {("V7", "A9")}), ["DUPLICATE"])

    def test_multiple_errors(self):
        bill = replace(BILL, vendor="V9", unit_cents=130)
        self.assertEqual(review(PO, GR, bill), ["VENDOR", "PRICE", "TOTAL"])

    def test_wrong_receipt(self):
        self.assertEqual(review(PO, replace(GR, po="P11"), BILL), ["ORDER"])

    def test_zero(self):
        bill = replace(BILL, quantity=0, total_cents=0)
        self.assertEqual(review(PO, GR, bill), ["QUANTITY"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
