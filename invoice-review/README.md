# Three-way invoice matching

A supplier bills for 21 bolts at the agreed price. The purchase order covers 100, but the warehouse has received only 80 and finance has already processed 60. **Only 20 remain billable.** The reviewer flags the extra unit even though the price and invoice total are correct.

## Interactive walkthrough

Open [demo.html](demo.html) on GitHub, choose **Download raw file** and open the downloaded file in a browser. It runs offline. Start with **One extra unit**, then change the quantity to 20. The invoice moves from hold to human approval. Select **Three exceptions** to see quantity, price and duplicate warnings together.

The browser demo illustrates three checks with fixed order details. The Python module below implements the broader set of controls.

## Run the Python tests

From the repository root, run the six built-in tests with Python 3.10 or later. No credentials, network access or third-party packages are needed.

```sh
python3 invoice-review/invoice_review.py
```

To experiment, open a Python shell inside `invoice-review` and try a partial delivery.

```python
from invoice_review import PO, GR, BILL, review
from dataclasses import replace

print(review(PO, GR, BILL))  # []
extra = replace(BILL, quantity=21, total_cents=2625)
print(review(PO, GR, extra))  # ['QUANTITY']
print(review(PO, GR, BILL, {("V7", "A9")}))  # ['DUPLICATE']
```

## How it works

| Input | What it establishes |
| --- | --- |
| Purchase order | Authorized supplier, item, currency, quantity and price |
| Goods receipt summary | Delivered quantity less units already billed |
| Invoice | Supplier claim and arithmetic to check |
| Previously seen invoices | Supplier and normalized invoice number pairs |

The [review function](invoice_review.py) collects all exceptions in one pass. Amounts use integer cents. An empty list means the invoice passed these checks and can go to a human approver. The function never posts or pays an invoice.

## Scope

All examples are synthetic. This rules-based prototype assumes validated input types, single-line orders, tax-free amounts and a pre-normalized duplicate register. It has no live SAP connection. A production implementation would need transactional updates to prevent concurrent invoices from consuming the same receipt balance.

A future document extraction layer could show the source text for each field and send uncertain readings to a reviewer before matching.
