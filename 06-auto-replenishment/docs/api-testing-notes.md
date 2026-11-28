# API testing notes

My own notes on the Postman collection in `../postman`, written so I can answer
questions about it without reading the file.

## What a three-way match is, and why this API refuses instead of reporting

Before a vendor invoice is paid, three documents have to agree: the purchase order says
what price we agreed, the GRN says how many units we actually accepted at the warehouse,
and the invoice says what the vendor is billing. A three-way match checks the invoice
against both of the other two. If the vendor billed Rs 161.95 where the PO says Rs 136.95,
or billed 48 units when we accepted 44, the invoice is held with those reasons attached.

The service refuses rather than reports because the two are not the same cost. A report
is read after the fact, which means the payment has already left, and recovering money
from a vendor is a credit note negotiation that can run for months. A refusal costs one
email on the day the invoice arrives. The same logic applies on the outbound side: a
customer ASN that is refused is a phone call to the buyer's category team, while the same
invoice going out unchecked is a rejected delivery, a debit note and a quantity sitting
in dispute. Every refusal in `04 Negative cases` maps to a loss that the refusal prevents,
which is the only reason to put a check in the write path instead of in a dashboard.

The honest limit is that a refusal only works where the data is in the system at the time
of the call. The API cannot tell me the vendor shipped the right goods in the wrong boxes;
it can only tell me the numbers on three documents do not line up.

## Why idempotency matters on a weekly PO job

The replenishment job runs once a week, works out which SKUs are below target cover, and
raises one PO per vendor. If it times out halfway and someone reruns it, or two people
run it, the naive outcome is a second PO going to the same vendor for the same stock. The
vendor ships both, we hold twice the cover we planned, and the money is committed.

`POST /purchase-orders` takes an idempotency key, defaulting to vendor plus ISO week, and
a repost with the same key returns the original `po_no` with `created: false` instead of
creating a second PO. That is the difference between "the job is safe to rerun" and "only
one person may run the job, once, and must watch it finish".

The collection tests this by posting the identical body twice and asserting the second
response carries `created: false` and the same `po_no`. A 200 on the second call is not
enough on its own: an API that silently created a second PO would also return 200, so the
flag and the number both have to be checked.

## What I would check first if a request returned 500

A 500 means the service broke rather than refused. A real refusal in this API is a 422
with a body naming the rule, so a 500 is always a bug on our side, not bad input being
caught.

In order:

1. **The server log, not the response.** A 500 body carries nothing useful. The traceback
   in the uvicorn output names the file and line, and that is usually the whole answer.
2. **What changed.** My own last commit first, since a rule edit in project 2 or 4 lands
   in this service through `app/rules.py` and can break a path I did not touch.
3. **Whether the request body is the trigger.** I replay the same request with one field
   changed at a time. If a missing `ean` breaks it and a present one does not, the bug is
   a null not being handled rather than anything structural.
4. **Whether the state is the trigger.** Many of these endpoints depend on rows written
   earlier, so I rerun the collection from `01 Setup` on a fresh database. If it passes
   clean and fails on the live one, the request is fine and the data it reads is not.
5. **Whether it should have been a 422.** If the input was genuinely invalid, the fix is
   not only the crash. It is a validation that returns a refusal with a reason, because
   anything that can 500 on bad input will eventually 500 in front of a vendor.

## How I would regression-test this API after a schema change

A schema change here means a field added, renamed or retyped, or a table changed. The
risk is not that the new field is wrong, it is that something reading the old shape goes
quietly wrong.

1. **Run both suites before touching anything** and keep the output. pytest and the
   collection both pass now, so any failure afterwards is mine.
2. **Run `python ../verify.py` from the repo root.** Projects 1 to 4 share the rule code
   this service imports, and the answer key is 75 rows of expected output. If the rules
   still agree with the key, the change did not move a number sideways.
3. **Run the collection against a database rebuilt from the CSV pack**, not against the
   one that was already open. A migrated database and a freshly created one can disagree,
   and only one of them is what a new environment will get.
4. **Read the diff on the response bodies, not only the status codes.** A renamed field
   leaves every status code at 201 and silently returns `null` where a caller expected a
   number. This is why the collection asserts on values and arithmetic, not just on 200:
   `cash_applied` equals invoiced less accepted claims, `on_hand` moved by the accepted
   quantity, `claim_by` is seven working days out recomputed on the test side.
5. **Re-check the refusals specifically.** A schema change that makes a check impossible
   to evaluate usually turns a 422 into a 201, which no happy-path test notices. The
   negative folder exists for exactly this: if `POST /skus` with a landing price above MRP
   starts succeeding, the rule stopped running.
6. **Then widen the input, not the number of tests.** If the change touched prices, I run
   the collection with a different SKU picked in setup, because one clean SKU passing does
   not prove the field works for a SKU with a blank EAN or no case pack.

The thing I would not do is add a test for every new field. The tests worth keeping are
the ones tied to a decision: what gets paid, what gets shipped, what gets refused.
