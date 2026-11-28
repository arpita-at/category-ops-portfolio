# Project 6: Auto-Replenishment Service (FastAPI)

The first five projects report. This one acts. It is a small service that runs the whole
flow both ways: procure to pay on the vendor side, order to cash on the buyer side, over
one SQLite database, with the rules from projects 2 and 4 enforced at the point of writing
instead of reported afterwards.

Nothing here is copied from the earlier projects. `app/rules.py` imports
`02-sku-master-checker/checker.py` and `04-pre-asn-check/pre_asn_check.py` and feeds them
live database rows, so a rule fixed in one place is fixed everywhere. All brands, vendors,
SKUs and prices come from the invented practice pack in `../data`.

```
                replenish.py                         vendor_sim.py
  sales + stock ----> PO ----> confirm ----> ASN ----> GRN ----> short claim
                      ^                                  |
   R1 to R12 on POST /skus                               v
                                                    stock ledger
                                                         |
  customer PO ----> sale order ----> invoice ----> ASN ----> GRN ----> payment
                    free stock only              C1 to C8        claims netted off cash
```

## What it enforces

| Where | Rule |
|-------|------|
| `POST /skus` | All twelve master data rules from project 2. A SKU with landing price above MRP is refused, naming R8 |
| `POST /purchase-orders` | Whole case packs only, one PO per vendor per ISO week (idempotent on vendor plus week) |
| `POST /purchase-orders/{po}/confirm` | A vendor may confirm less than ordered, never more |
| `POST /asns` | An ASN may never declare more than the PO still has open |
| `POST /grns` | Accepted plus rejected must equal received. Only accepted units reach the stock ledger. A short opens a claim due in 7 working days |
| `POST /vendor-invoices` | Three way match on PO price, GRN accepted quantity and the header total. A mismatch is held, not paid |
| `POST /sale-orders` | Allocation never takes free stock below zero |
| `POST /customer-asns` | All eight pre-ASN checks from project 4. A stale price is refused with C1 and a suggested fix |
| `POST /payments` | Cash applied is the invoiced value less the claims the buyer has accepted |

## P2P endpoints

| Method | Path | What it does |
|--------|------|--------------|
| POST | `/skus` | Add a SKU, but only if it breaks none of the twelve master data rules |
| POST | `/purchase-orders` | Raise a PO in whole case packs, idempotent per vendor per ISO week |
| POST | `/purchase-orders/{po_no}/confirm` | Vendor confirmation, at or below the ordered quantity |
| POST | `/asns` | Vendor ASN, capped at the PO's open quantity |
| POST | `/grns` | Receipt. Accepted units to stock, the short to a claim with its claim-by date |
| POST | `/vendor-invoices` | Three way match. Returns `matched` or `held` with the reasons |
| GET | `/purchase-orders` | Every PO with its lines and open quantity, filterable by status |
| GET | `/skus` | Read the master, filterable by vendor. Without it a caller can write a SKU but never look one up |
| GET | `/stock` | On hand, allocated and free per SKU, summed from the ledger |
| GET | `/claims` | Claims, filterable by side (`vendor` or `customer`) and status |

## O2C endpoints

| Method | Path | What it does |
|--------|------|--------------|
| POST | `/customer-pos` | The buyer's PO. Its landing price is the only price the invoice may carry |
| POST | `/sale-orders` | Allocate free stock at the customer PO's price |
| POST | `/sale-orders/{so_no}/invoice` | Invoice exactly what was allocated |
| POST | `/customer-asns` | Runs C1 to C8 first. A failure is refused with the check and the fix |
| POST | `/customer-grns` | The buyer's receipt. A short opens a customer claim, an excess is logged as a data gap |
| POST | `/payments` | Cash applied, with accepted claims netted off |
| GET | `/customer-pos` | Customer POs and their status |
| GET | `/data-gaps` | Excess receipts and other gaps the flow found |
| GET | `/health` | SKU count, open POs, open claims |

19 endpoints over 17 paths. The full schema, with every request and response model, is in
the interactive docs.

## Running it

```bash
pip install -r ../requirements.txt
cd 06-auto-replenishment
uvicorn app.main:app --reload
```

Interactive OpenAPI docs, which is the easiest way to try a call:
**http://127.0.0.1:8000/docs**

The database is created from the CSV pack on startup, at `06-auto-replenishment/ops.db`.
It is rebuilt on every start and is gitignored, so nothing is carried over between runs.

## The jobs

```bash
# one simulated day end to end, no server needed
python jobs/run_day.py

# or against a running server
python jobs/replenish.py  --base-url http://127.0.0.1:8000
python jobs/vendor_sim.py --base-url http://127.0.0.1:8000 --seed 42
```

| Job | What it does |
|-----|--------------|
| `jobs/replenish.py` | Project 3 logic through the API: days of cover from 30 day sales, live stock and open PO quantity, target 21 days, lead time 7, rounded to case pack, one PO per vendor |
| `jobs/vendor_sim.py` | A seeded pretend vendor. Confirms, ships, and delivers with the odd short or damaged line, so claims have something to bite on |
| `jobs/run_day.py` | Drives both through `fastapi.testclient` on a throwaway database, then sells the stock on to a buyer and collects the cash. Prints the day |

`run_day.py` on the committed data pack, as of 30 November 2026, seed 42:

```
1. Replenishment
   SKUs below target cover: 16 across 6 vendors
   raised PO00001  V01 Playwell Traders       3 lines  Rs   303,811.20
   raised PO00002  V02 Kidzone Supply         1 lines  Rs     2,626.80
   raised PO00003  V03 Cradle Distributors    4 lines  Rs    84,889.20
   raised PO00004  V04 Tiny Steps Pvt         3 lines  Rs   112,629.00
   raised PO00005  V05 Homeline Imports       2 lines  Rs    15,147.00
   raised PO00006  V06 Casa Goods             3 lines  Rs    94,149.00
   second run the same week: 0 new POs, 0 stopped by the idempotency key, 0 SKUs still below target

2. Vendor deliveries
   POs served: 6   units accepted into stock: 2,100   units rejected: 6
   short claims opened: 8, Rs 13,160.40 at PO landing price

3. Order to cash
   invoice CINV00001 raised for Rs 7,570.20, pre-ASN checks PASS, ASN CASN00001
   customer claim CLM00009  SKU0002  2 units short  Rs 273.90  claim by 2026-12-09
   cash applied Rs 7,296.30 = invoiced Rs 7,570.20 less claims Rs 273.90
```

## Tests

```bash
cd 06-auto-replenishment
python -m pytest tests -q
```

Each acceptance check is its own file. `tests/conftest.py` gives every test a TestClient on
a fresh temp SQLite database seeded from `../data`, with the as-of date fixed at
30 November 2026, so the claim dates and the numbers are repeatable.

```
7 passed in 0.37s
```

## Acceptance checks

| # | Check | Result |
|---|-------|--------|
| t1 | Low stock on the 5 SKUs with the least cover raises one PO per vendor, 4 POs for 4 vendors, every line a whole multiple of case pack (24, 24, 12, 12, 12) | `test_t1_replenish_one_po_per_vendor.py` |
| t1 | A second replenishment run in the same ISO week creates no new PO, and reposting the same order returns the same PO number with `created: false` | same file |
| t2 | A vendor declares 48 on the ASN, 10 never arrive and 4 of the rest are damaged: the ledger moves the 34 accepted units and nothing else, the claim is for 14 units, and it is due 2026-12-09, which is 7 working days and 9 calendar days after the GRN | `test_t2_short_grn_claim.py` |
| t3 | A SKU at landing price 625 against MRP 499 is refused with 422, naming R8 "Landing price above MRP", and is not written | `test_t3_sku_landing_above_mrp.py` |
| t4 | The buyer revises the PO price by Rs 40 after invoicing: the ASN is refused with C1, the expected price and a fix that names the PO landing price. No ASN row, sale order still `invoiced` | `test_t4_old_price_fails_c1.py` |
| t5 | A sale order one unit above free stock is refused with 422 and the free figure, no sale order and no allocation. The same order at exactly free stock is accepted | `test_t5_sale_order_over_free_stock.py` |
| t6 | On a closed customer PO: invoiced Rs 7,570.20 less the accepted claim Rs 273.90 equals cash applied Rs 7,296.30 | `test_t6_cash_applied_nets_claims.py` |

Run `python ../verify.py` from the repo root to confirm projects 1 to 4 still match all 75
answer-key rows after any rule change here, because the rules are shared code.

## API tests over HTTP (Postman)

```bash
cd 06-auto-replenishment
uvicorn app.main:app --port 8000 &
newman run postman/category-ops-api.postman_collection.json \
  -e postman/local.postman_environment.json
```

28 requests, 90 assertions, in four folders: setup, P2P, O2C and the refusals. The
collection picks its own SKU from `/skus` and `/stock` and chains PO, ASN, GRN, invoice
and payment numbers through collection variables, so nothing is hardcoded. It runs on
every push in `.github/workflows/ops-checks.yml`.

pytest proves a rule against the database in-process; the collection proves the same rule
over HTTP, with the status code and the error body a caller actually receives. See
[`postman/README.md`](postman/) for what each folder covers and
[`docs/api-testing-notes.md`](docs/api-testing-notes.md) for the reasoning.

```
requests 28   test-scripts 28   assertions 90   failed 0
```

## Two minute demo

Start the server, open `/docs`, and `POST /skus` with a landing price above MRP: the service
refuses it and names R8. Then run `python jobs/run_day.py` and walk down the printed day:
16 SKUs below cover, six POs raised, one short claim per short line with its claim-by date,
then the same stock sold on and the claim netted off the cash.
