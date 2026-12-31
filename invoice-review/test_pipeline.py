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

    def test_plausible_ocr_error(self):
        erp = MockERP()
        result = erp.process("OCR", SAMPLE.replace("A9", "AY"), ocr=True)
        self.assertEqual(result["issues"], ["VERIFY_OCR"])
        self.assertIsNone(result["draft"])
        self.assertEqual(erp.reserved, 0)
        self.assertTrue(erp.process("verified", SAMPLE)["draft"])

    def test_invalid_png(self):
        from pipeline import recognize_png
        with self.assertRaises(ValueError):
            recognize_png(b"not a PNG")

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract unavailable")
    def test_real_ocr_cli(self):
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import BytesIO, TextIOWrapper, StringIO
        import json
        import pipeline
        try:
            from PIL import Image, ImageFont, ImageDraw
        except ImportError:
            self.skipTest("Pillow unavailable")
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", 46)
        except OSError:
            self.skipTest("DejaVu Sans unavailable")
        image = Image.new("RGB", (1100, 750), "white")
        ImageDraw.Draw(image).multiline_text((50, 50), SAMPLE, fill="black",
                                             font=font, spacing=25)
        raw = BytesIO()
        image.save(raw, "PNG")
        raw.seek(0)
        out = StringIO()
        with patch("sys.stdin", TextIOWrapper(raw)), patch("sys.argv", ["pipeline.py", "--ocr"]):
            with redirect_stdout(out):
                pipeline.main()
        row, = json.loads(out.getvalue())
        self.assertIn("VERIFY_OCR", row["issues"])
        self.assertIsNone(row["draft"])
        self.assertIn("Quantity: 20", [e["source"].strip() for e in row["evidence"]])
        self.assertIn("Total: 25.00", [e["source"].strip() for e in row["evidence"]])

    def test_casebook_contract(self):
        from casebook import build
        book = build()
        self.assertEqual(book["schema"], "invoice-review/v1")
        self.assertTrue(book["synthetic"])
        cases = book["cases"]
        self.assertEqual(len(set(c["case_id"] for c in cases)), 6)
        refs = [e["ref"] for c in cases for e in c["evidence"]]
        self.assertEqual(len(refs), len(set(refs)))
        self.assertEqual(cases[0]["evidence"][5]["ref"], "partial-delivery:L6")
        self.assertEqual(cases[0]["evidence"][5]["source"], "Quantity: 21")
        balance = book["receipt"]["received"] - book["receipt"]["already_billed"]
        for case in cases:
            self.assertEqual(case["available_before"], balance)
            if case["state"] == "held":
                self.assertIsNone(case["draft"])
                self.assertTrue(case["explanations"])
            else:
                self.assertEqual(case["draft"]["action"], "SIMULATED_PARK")
                balance -= case["draft"]["quantity"]
            self.assertEqual(case["available_after"], balance)
        self.assertEqual(balance, 0)
        self.assertEqual(build(), book)

    def test_batch(self):
        erp = MockERP()
        rows = [erp.process(k, v) for k, v in EXAMPLES.items()]
        self.assertEqual([r["issues"] for r in rows], [
            ["QUANTITY"], [], ["DUPLICATE"], ["Ambiguous unit_cents on lines 7 and 9"],
            ["VENDOR", "TOTAL"], ["RESERVED"]])
        self.assertEqual(sum(bool(r["draft"]) for r in rows), 1)
        self.assertEqual(erp.reserved, 20)
        self.assertEqual([r["available_before"] for r in rows], [20, 20, 0, 0, 0, 0])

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
