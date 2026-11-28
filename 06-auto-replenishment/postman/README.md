# Postman collection: the auto-replenishment API

28 requests and 90 assertions against the FastAPI service in `../app`. One run is one
working day on the vendor side and the buyer side, plus every refusal the service is
built to make.

Nothing here touches a real system. Every SKU, vendor and price comes from the invented
practice pack in `../../data`.

| File | What it is |
|------|------------|
| `category-ops-api.postman_collection.json` | The collection, Postman schema v2.1 |
| `local.postman_environment.json` | One variable, `baseUrl`, pointing at `http://127.0.0.1:8000` |

## What it covers

Folders run in order and chain through collection variables, so no SKU code, PO number
or invoice number is written into the collection by hand. `01 Setup` reads `/health`,
`/skus` and `/stock`, picks a SKU that can actually be ordered and sold, and writes it
to collection variables that every later request reads.

**01 Setup**

- `/health` returns 200 and a SKU count above zero, so a later failure cannot be the
  data pack failing to load
- `/skus` returns the master and the candidates are filtered down to the ones with an
  EAN, an MRP, a landing price at or below MRP and a case pack
- `/stock` picks the first candidate with enough free stock, and checks that free equals
  on hand less allocated

**02 P2P**

- `POST /purchase-orders` raises the PO and the identical repost returns `created: false`
  with the same `po_no`
- `POST /purchase-orders/{po}/confirm` confirms the ordered quantity
- `POST /asns` declares the shipment
- `POST /grns` receives it four units short: only the accepted units reach the ledger,
  one claim opens, and `claim_by` is checked against seven working days recomputed in
  the test rather than read back from the response
- `GET /claims` finds that claim in the open vendor list
- `GET /stock` confirms on hand rose by the accepted quantity and nothing more
- `POST /vendor-invoices` twice: one that matches three ways and is `matched`, one at a
  higher price and a higher quantity that comes back `held` with both reasons

**03 O2C**

- `POST /customer-pos`, `POST /sale-orders`, `POST /sale-orders/{so}/invoice` happy path,
  with the allocated price checked against the customer PO rather than the item master
- `POST /customer-asns` passes checks C1 to C8
- `POST /customer-grns` two units short opens a customer claim with the same seven
  working day clock
- `POST /payments` asserts cash applied equals invoiced less accepted claims

**04 Negative cases**

| Request | Expected |
|---------|----------|
| `POST /skus` with landing price above MRP | 422, rule `R8` in the body, and R8 is the only rule that fired |
| `POST /purchase-orders/{po}/confirm` above ordered | 422 naming the ordered quantity |
| `POST /asns` above the PO open quantity | 422 naming the open quantity |
| `POST /purchase-orders` with a part case quantity | 422 naming the case pack |
| `POST /sale-orders` above free stock | 422 with the free figure in the body |
| `POST /customer-asns` on a stale invoice price | 422 with check `C1`, the expected price and a non-empty `suggested_fix` |

The C1 case is built through the API alone: the buyer amends their PO by appending the
same SKU at a higher landing price instead of editing the first line, the invoice is cut
against the original line, and the pre-ASN check catches the gap.

## Running it

Start the service first, from the `06-auto-replenishment` folder:

```bash
uvicorn app.main:app --port 8000
```

The database is rebuilt from the CSV pack on every start, so a run never depends on the
run before it. The collection is still safe to run twice against one live service:
document numbers that have to be unique carry a per-run id.

### In the Postman UI

1. **Import** and pick both files in this folder.
2. Select the **Category Ops API local** environment, top right.
3. Open the collection, **Run collection**, keep the folder order, **Run**.

### Headless with newman

```bash
npm install -g newman

newman run postman/category-ops-api.postman_collection.json \
  -e postman/local.postman_environment.json
```

Without installing it:

```bash
npx newman run postman/category-ops-api.postman_collection.json \
  -e postman/local.postman_environment.json
```

An HTML report instead of terminal output:

```bash
npm install -g newman-reporter-htmlextra

newman run postman/category-ops-api.postman_collection.json \
  -e postman/local.postman_environment.json \
  -r htmlextra --reporter-htmlextra-export output/newman-report.html
```

Override `baseUrl` without touching the environment file:

```bash
newman run postman/category-ops-api.postman_collection.json \
  --env-var baseUrl=http://127.0.0.1:9000
```

`newman run` exits non-zero if any assertion fails, which is what makes it usable in CI.
The run in `.github/workflows/ops-checks.yml` starts uvicorn in the background, waits for
`/health`, then runs exactly the command above.

## Last local run

```
┌─────────────────────────┬──────────────────┬─────────────────┐
│                         │         executed │          failed │
├─────────────────────────┼──────────────────┼─────────────────┤
│              iterations │                1 │               0 │
├─────────────────────────┼──────────────────┼─────────────────┤
│                requests │               28 │               0 │
├─────────────────────────┼──────────────────┼─────────────────┤
│            test-scripts │               28 │               0 │
├─────────────────────────┼──────────────────┼─────────────────┤
│      prerequest-scripts │                8 │               0 │
├─────────────────────────┼──────────────────┼─────────────────┤
│              assertions │               90 │               0 │
└─────────────────────────┴──────────────────┴─────────────────┘
```

The pytest suite in `../tests` and this collection cover the same rules on purpose.
pytest proves the rule against the database in-process; the collection proves the same
rule over HTTP, with the status code and the shape of the error body the caller actually
receives. A refusal that returns the right rule code with the wrong status code passes
one and fails the other.
