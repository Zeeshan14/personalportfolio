# Invoice review · Offline three-way matching

A supplier bills for 21 bolts. The purchase order covers 100 and the warehouse has received 80, but finance has already billed 60. Only **20 units** remain. Even an invoice with the correct price and arithmetic can exceed that balance.

![Three exceptions in the interactive demo. The invoice is a duplicate, exceeds available quantity and has the wrong unit price.](interactive-preview.png)

[View the automated checks](https://github.com/Zeeshan14/personalportfolio/actions/workflows/invoice-review.yml) · [Interactive example](demo.html) · [Batch review](dashboard.html)

## Try it without installing anything

Download the raw [batch dashboard](dashboard.html) and open it in a browser. Expand **Partial delivery** to inspect line 6, then **Overlapping claim** to see how an earlier draft changed the available balance. The six synthetic documents share one batch. One becomes a simulated draft and five go on hold.

For a separate interactive exercise, download [the quantity and price sandbox](demo.html). Change the quantity from 21 to 20 and try **Three exceptions**. This standalone JavaScript exercise covers three controls and uses fixed example data. The Python pipeline below generates the full evidence report.

## Run locally

From the repository root with Python 3.10 or later, run the following commands in a POSIX shell. The text path and built-in examples require only the standard library.

```sh
cd invoice-review
python3 pipeline.py
python3 pipeline.py --html > review.html
python3 pipeline.py --stdin < sample.txt
python3 -m unittest -v invoice_review test_pipeline
```

Open `review.html` locally. JSON is the default output. A hold is a successful review with a nonempty `issues` list. A document conversion failure instead returns a nonzero exit code. Each invocation starts a fresh simulation.

**Optional text PDF support.** Install Poppler with `pdftotext` on PATH. Run `python3 pipeline.py --stdin --html < invoice.pdf > pdf-review.html` for a PDF with selectable text in the same layout as [sample.txt](sample.txt). The PDF test generates fixtures in memory and skips if Poppler or the optional Python package `reportlab` is missing. No cloud credentials, model weights or paid services are required.

## Optional local OCR

For clean synthetic English PNGs, install Pillow, Tesseract with English data and the DejaVu Sans font for the optional test. Run `python3 pipeline.py --ocr --html < invoice.png > transcript.html`. Use a single image up to 2 MB and 8 megapixels.

**Every OCR result goes on hold.** During a local Tesseract 5.5.0 run on the generated test image, A9 became AY. The spelling was plausible, so format validation alone would have missed it. Compare the transcript with the image and submit corrected, independently verified text through `--stdin`. This is also the manual path if OCR is unavailable. No unverified transcript can reserve a unit.

## Input contract

Use trusted synthetic documents only. Keep one item per document, one label and value per line separated by a colon. Field order and label case are flexible. The parser also recognizes aliases such as Qty, PO and Supplier. Identifiers use ASCII letters, digits, underscores and hyphens. Prices use a decimal point and up to two fractional digits. The example order is denominated in USD.

Missing, repeated, unsupported or malformed fields block draft creation. The text and PDF path does not handle scans. Avoid arbitrary supplier templates, tax lines or multi-item bills. The PDF path reads the text layer and cannot verify what appears visually on a page. Source text is included in the output. Keep real records out of this demo and repository.

## Architecture

```text
Text / PDF ── decode ──────┐
                           ├─ extract fields + lines → validate → match → JSON / HTML
PNG ── Tesseract → hold ───┘                                    │
                                             eligible non-OCR input → simulated draft
```

1. **Decode** · [pipeline.py](pipeline.py) accepts UTF-8 or calls local Poppler for PDFs. It rejects blank text, conversion failures and inputs over 2 MB. Extracted text is capped at 64 KiB after conversion.
2. **Extract** · Deterministic label rules retain original lines and their extracted text line numbers. Identifiers are normalized and decimal amounts become integer cents. This stage uses no AI or OCR.
3. **Match** · [invoice_review.py](invoice_review.py) compares the invoice against order P10, its receipt and the supplier invoice register. It returns all applicable business exceptions.
4. **Simulate** · MockERP starts with invoice A8 already recorded. Each successful draft reserves units and records the supplier and invoice number in memory. Held documents consume nothing. A later eligible claim can fail because an earlier draft reserved the balance. Processing order matters.
5. **Inspect** · JSON exposes evidence, issues, availability before each review and any simulated payload. The offline HTML view escapes document text and expands each record for inspection. No SAP calls, postings, approvals or payments occur.

## Matching rules and limitations

- **Receipt balance.** The order authorizes 100 units. The warehouse received 80 and finance already billed 60, leaving 20 available. Invoice B1 claims 21, so the reviewer holds it.
- **Conflicting values.** Invoice C1 lists two unit prices. The parser preserves both source lines and blocks the draft until a reviewer resolves the conflict.
- **Overlapping claims.** The first valid draft reserves all 20 units. A later invoice with a different number passes the duplicate check but fails the balance check.

The simulator keeps reservations in memory. A production service would need atomic reservations, cancellation and release, persistent duplicate detection, authenticated ERP access, and an approval process. Untrusted documents would need isolated parsing, and OCR accuracy would need evaluation against labeled examples.

## Tests and fixtures

[Extraction and integration tests](test_pipeline.py) exercise alternate labels, precision, missing and ambiguous data, decoding, PDF text and blank pages, escaping, retries and batch state. Six earlier tests live in the matching module. The dashboard is a generated snapshot of `EXAMPLES` in the pipeline. To refresh it, run `python3 pipeline.py --html > dashboard.html` from this directory.

The PNG test renders an invoice in memory, calls the actual local Tesseract executable and checks two fields plus the mandatory hold. A separate unit test supplies a deliberately misread identifier. These checks do not measure general OCR accuracy.

For optional visual checks install Python Playwright and Chrome or Chromium, then run `python3 browser_check.py` in this directory. It opens both HTML files directly at 390 and 1280 pixels, tests the disclosure and presets, and saves four screenshots locally. The demos themselves have no install requirements.
