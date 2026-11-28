# Rules

| Rule | Check | Why it matters |
|------|-------|----------------|
| R1 | EAN missing | The PO line cannot be matched to the catalog |
| R2 | EAN not 13 digits | Usually a typing error or a dropped leading zero |
| R3 | EAN check digit wrong | The barcode will not scan at the warehouse |
| R4 | Same EAN on two SKUs | Receipts land on the wrong SKU |
| R5 | HSN missing or not 4 to 8 digits | The invoice cannot be raised correctly |
| R6 | GST rate does not match the HSN map | Invoice tax differs from the PO, so price checks fail |
| R7 | MRP missing or zero | The invoice cannot print an MRP |
| R8 | Landing price above MRP | Illegal to sell above MRP |
| R9 | Selling price above MRP | Same, and the ASN is rejected for price difference |
| R10 | MRP differs from the MRP on an open PO | The buyer revised the PO and the item master is stale |
| R11 | Length, width, height or weight missing | Freight and warehouse slotting fail |
| R12 | Case pack missing or zero | Orders cannot be rounded to full cases |

## EAN-13 check digit

Take the first 12 digits, multiply them by 1, 3, 1, 3 and so on from the left, add the
results, and the check digit is the amount needed to reach the next multiple of 10.

```
c = (10 - (sum of d_i * w_i for i in 1..12) mod 10) mod 10,  w_i = 1 for odd i, 3 for even i
```

In `checker.py`:

```python
def ean13_check_digit(first12):
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(first12))
    return (10 - total % 10) % 10
```

## Adding a rule

1. Add one line to the `RULES` list at the top of `checker.py`: code, description, expected value.
2. Add the check inside the per-SKU loop and call `flag(row, "R13", found, expected)`.

Nothing else changes. The gap list, the brand summary and the owner notes pick it up.
