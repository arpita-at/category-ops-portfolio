# Project 4: Pre-ASN Invoice Check (Python)

`pre_asn_check.py` checks each invoice against its PO before the ASN is created and says
PASS or FAIL, with the reason for every failed line.

An ASN that does not match the PO is rejected, or it ends in a short GRN and a claim weeks
later. Catching the mismatch before dispatch is cheaper than any fix after it.

## Running it

```bash
python pre_asn_check.py --data ../data
```

Standard library only. Runs on the whole pack in under a tenth of a second.

```
Invoices checked: 18   passed: 6   failed: 12
Value at risk on failed lines: Rs 296,781.96
  C1  Invoice price differs from the PO landing price by more than Rs 0.50   7
  C2  Invoice qty is more than the PO's open qty                             1
  C3  MRP in the SKU master differs from the PO's MRP                        4
  C4  Invoice price is above MRP                                             1
  C5  Invoiced SKU is not on the PO                                          1
  C6  EAN missing for an invoiced SKU                                        1
  C7  Invoice header total differs from the sum of its lines                 1
  C8  GST rate on the SKU does not match its HSN                             1
```

## Checks

| Check | Fails when | Typical cause |
|-------|-----------|---------------|
| C1 | Invoice price differs from the PO's landing price by more than Rs 0.50 | The buyer revised the PO after the order was punched |
| C2 | Invoice qty is more than the PO's open qty (PO qty minus quantity already on earlier ASNs) | Over-shipping, or a second ASN on the same PO |
| C3 | MRP in the SKU master differs from the PO's MRP | Item master not updated after a PO revision |
| C4 | Invoice price is above MRP | Same as C3, or a wrong price |
| C5 | Invoiced SKU is not on the PO | Wrong item picked or punched |
| C6 | EAN missing for an invoiced SKU | The line cannot be matched on the buyer's side |
| C7 | Invoice header total differs from the sum of its lines | Manual edit or rounding error |
| C8 | GST rate on the SKU does not match its HSN | Tax differs from the PO, so the total does not match |

## Outputs

| File | What it holds |
|------|---------------|
| `output/invoice_status.csv` | invoice_no, po_no, PASS or FAIL, failed line count, invoice total, value at risk |
| `output/failed_lines.csv` | invoice_no, sku, check, invoice value, expected value, suggested fix |

Every failed line carries a plain English fix, for example
`Update MRP for SKU0288 from 799 to 889`.

## Acceptance checks

- Every failing invoice in `answer_key.csv` fails here for the listed reason, and every
  clean invoice passes: **17 expected findings, 17 found, no false positives**.
- Runs on the whole pack in well under 10 seconds with one command.
- Each failed line carries a plain English fix.

Run `python ../verify.py` from the repo root to confirm against the answer key.

## Two minute demo

Run it, open `failed_lines.csv`, walk through one C1 failure (PO revised, invoice at the old
price) and one C3 failure (MRP in the master is older than the PO), and say what you would
ask the brand manager to change.
