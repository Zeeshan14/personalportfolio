import shutil
import unittest

from invoice_review import BILL
from pipeline import EXAMPLES, SAMPLE, MockERP, dashboard, decode, extract


class IntakeTests(unittest.TestCase):
    def test_aliases_and_cents(self):
        text = SAMPLE.replace("Quantity", "QTY").replace("25.00", "25")
        bill, evidence, issues = extract(text)
        self.assertEqual(bill, BILL)
        self.assertEqual(issues, [])
        self.assertEqual(evidence[5], dict(line=6, field="quantity", source="QTY: 20"))

    def test_ambiguities(self):
        for change in ["Qty: 20", "Freight: 5", "Tax: 12", "Notes"]:
            self.assertIsNone(extract(SAMPLE + "\n" + change)[0])

    def test_missing_or_invalid(self):
        for value in ["", "1.255", "1,25", "-1", "NaN", "1e3"]:
            self.assertIsNone(extract(SAMPLE.replace("1.25", value))[0])
        self.assertIn("Missing number", extract(SAMPLE[12:])[2])

    def test_decode(self):
        self.assertEqual(decode(SAMPLE.encode()), SAMPLE)
        for data in [b"", b"\xff", b"x"*65537, b"x"*2000001, b"%PDF-broken"]:
            with self.assertRaises(ValueError):
                decode(data)

    def test_batch(self):
        erp = MockERP()
        rows = [erp.process(k, v) for k, v in EXAMPLES.items()]
        self.assertEqual([r["issues"] for r in rows], [
            [], ["QUANTITY"], ["DUPLICATE"], ["Ambiguous unit_cents on lines 7 and 9"],
            ["VENDOR", "TOTAL"], ["RESERVED"]])
        self.assertEqual(sum(bool(r["draft"]) for r in rows), 1)
        self.assertEqual(erp.reserved, 20)

    def test_retry_and_release(self):
        erp = MockERP()
        self.assertIsNone(erp.process("bad", SAMPLE + "\nQty: 20")["draft"])
        self.assertTrue(erp.process("corrected", SAMPLE)["draft"])
        self.assertEqual(erp.process("retry", SAMPLE.lower())["issues"], ["DUPLICATE"])

    def test_escape(self):
        html = "".join(dashboard([MockERP().process("<script>", SAMPLE + "\n<script>")]))
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    @unittest.skipUnless(shutil.which("pdftotext"), "Poppler unavailable")
    def test_pdf(self):
        try:
            from reportlab.pdfgen.canvas import Canvas
        except ImportError:
            self.skipTest("Install ReportLab to generate test PDFs")
        from io import BytesIO
        for sample in (SAMPLE, ""):
            out = BytesIO()
            canvas = Canvas(out)
            for i, line in enumerate(sample.splitlines()):
                canvas.drawString(42, 740 - i * 22, line)
            canvas.showPage()
            canvas.save()
            if sample:
                self.assertEqual(extract(decode(out.getvalue()))[0], BILL)
            else:
                with self.assertRaisesRegex(ValueError, "No readable text"):
                    decode(out.getvalue())


if __name__ == "__main__":
    unittest.main()
