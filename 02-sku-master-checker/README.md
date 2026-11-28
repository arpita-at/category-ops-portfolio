# Project 2: SKU Master Data Gap Checker (Python)

`checker.py` reads a 300 SKU flat file and lists every data gap per SKU, with the rule
broken and the brand owner who must fix it, before any PO or ASN goes out.

Master data gaps are the most common reason an ASN is rejected or a GRN goes short. This
tool finds them early and routes each one to a named owner.

## Running it

```bash
python checker.py --data ../data
```

Standard library only, no install needed.

```
Gaps found: 40 across 40 SKUs, routed to 3 brand owners
  R1   EAN missing                                4
  R2   EAN not 13 digits                          3
  R3   EAN check digit wrong                      4
  R4   Same EAN on two SKUs                       4
  R5   HSN missing or not 4-8 digits              3
  R6   GST rate does not match the HSN map        3
  R7   MRP missing or zero                        3
  R8   Landing price above MRP                    3
  R9   Selling price above MRP                    3
  R10  MRP differs from the MRP on an open PO     4
  R11  Length, width, height or weight missing    3
  R12  Case pack missing or zero                  3
```

## Outputs

| File | What it holds |
|------|---------------|
| `output/gaps.csv` | sku, brand, rule, rule text, found value, expected value, owner |
| `output/summary_by_brand.csv` | count of gaps per brand per rule |
| `output/messages/<owner>.txt` | a short note to each brand owner listing their SKUs to fix |

## Rules

See [rules.md](rules.md) for the full list and why each one matters. The rules live in one
`RULES` list at the top of the script, so adding a rule is one line there plus one check.

## Acceptance checks

- Finds every planted error in `answer_key.csv`: **12 rules, 40 planted errors, 40 found,
  no false positives**.
- Flags nothing on the clean SKUs.
- Runs with one command: `python checker.py --data ../data`.
- Rules live in one list at the top of the script.

Run `python ../verify.py` from the repo root to confirm against the answer key.

## Two minute demo

Run the script, open `gaps.csv`, show one SKU whose MRP is older than the PO's MRP and
explain why that ASN would be rejected, then show the note that goes to that brand's owner.
