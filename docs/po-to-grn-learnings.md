# PO to GRN: what I learned building this

Interview prep. Part A is the seven rules the whole flow runs on. Part B is what each
project does, how to run it and the sixty seconds I would say about it. Part C is the
nine questions I expect, with the answer and the file I would open while giving it.

Everything here is generic category operations practice. All brands, vendors, SKUs,
prices and documents in this repo are invented.

---

## Part A: the seven rules

**1. The invoice must equal what physically shipped.** Not what was ordered, not what was
promised. If the invoice says 120 and 100 units go on the truck, the buyer's GRN will say
100 and the 20 unit gap becomes a debit note weeks later. The invoice is the document
everything downstream is matched against, so it has to be true at the moment of dispatch.

**2. Price must match the PO landing price, tax included, and a revised PO means
re-invoicing.** Landing price is what the buyer pays per unit, inclusive of tax. The
tolerance is small, in this repo fifty paise a unit. If the buyer revises the PO after the
invoice is cut, the old invoice is now wrong: it has to be cancelled and re-raised against
the revised PO. Re-invoicing is the fix, not an argument about who revised what.

**3. MRP in the item master must match the MRP on the PO.** The buyer's system checks the
MRP it holds against the MRP on the invoice line. A stale master MRP fails the line even
when the price is right, and a price above MRP is never allowed, because MRP is a legal
ceiling, not a target.

**4. EAN is the join key, and a missing EAN breaks matching.** Internal SKU codes differ
between the two sides. The 13 digit EAN is what joins a PO line to an invoice line to an
ASN line to a GRN line. A blank EAN, a 12 digit EAN or a wrong check digit means the line
cannot be matched at all, so it will not be received even when the goods are on the dock.
The same EAN on two SKUs is just as bad: the receipt lands against the wrong item.

**5. The ASN may not exceed the PO's open quantity, and the PO expiry date is the
deadline.** Open quantity is PO quantity less what earlier ASNs already declared. An ASN
above it is rejected outright. An expired PO cannot be received at all, so stock sitting in
the warehouse against a PO that expires on Friday is a problem to solve on Wednesday, not
on Monday after.

**6. Shortfall, fill rate and claims.** Short quantity is invoiced less accepted. Fill rate
is accepted divided by PO quantity, which is the number the buyer judges the vendor on, and
it is deliberately measured against the PO and not against the invoice, because under
shipping is the vendor's problem too. A short claim closes in about seven working days, and
it needs the signed invoice as proof of delivery. Without the acknowledged copy there is no
claim, only a disagreement. Excess, where accepted is above invoiced, is almost never a
free gift: it usually means a missing invoice line, a second shipment nobody recorded, or a
receipt booked against the wrong PO. Treat it as a data gap and go find the missing record.

**7. GST rate follows the HSN code.** Each HSN prefix carries one rate. If the item master
says 12 percent and the HSN says 5 percent, the tax on the invoice differs from the tax the
buyer's PO expects, the totals do not reconcile, and the invoice is held in accounts
payable. Fix the master, not the invoice.

---

## Part B: the six projects

**1. PO-to-GRN Tracker (Excel).** One workbook that shows, per PO line, what was ordered,
invoiced, declared on the ASN and accepted at GRN, with short and excess in units and
rupees, fill rate, and open PO ageing against expiry. Run: open
`01-po-to-grn-tracker/PO_to_GRN_Tracker.xlsx`, or rebuild it with
`python build_tracker.py --data ../data`.

> Sixty seconds: this is the one sheet I would want on day one. Four documents joined on PO
> number plus EAN with SUMIFS, so every line shows ordered, invoiced, shipped and accepted
> side by side. The Action list tab opens first and it is only three things: claims to
> raise, POs expiring in seven days, and excess receipts to investigate. Twenty POs, 150
> lines, three brands. Short value is costed at PO landing price, because a claim is a
> rupee number, not a unit number.

**2. SKU Master Data Gap Checker (Python).** Twelve rules over a 300 SKU flat file: EAN
length, check digit and duplicates, HSN format, GST against the HSN map, MRP against
landing price, selling price and the MRP on an open PO, missing dimensions or weight, and
missing case pack. Run: `cd 02-sku-master-checker && python checker.py --data ../data`.

> Sixty seconds: every rejected invoice I have seen traces back to master data, so this
> checks the master before anything is raised. It writes one gap list, a count per brand and
> rule, and a short note per brand owner naming only the SKUs they have to fix, because a
> 300 row file sent to three people gets ignored and a six line list gets done. It catches
> all 40 planted errors with no false positives.

**3. Shortfall Planner (Excel).** Thirty day sales, stock on hand and open PO quantity turn
into days of cover and a SKU level shortfall per channel, rounded to case pack and drafted
into a vendor wise PO. Run: open `03-shortfall-planner/Shortfall_Planner.xlsx`, or rebuild
with `python build_planner.py --data ../data`.

> Sixty seconds: the point is that nobody orders units, they order cases, so the shortfall
> is always rounded up to case pack. Target cover and lead time are two cells on the
> Settings tab and they drive every row, so a buyer can ask what happens at 28 days of
> cover and see the answer immediately. Open PO quantity is counted once per SKU so it is
> never double counted across channels. It surfaced 5 stock-out risks and 3 dead-stock SKUs.

**4. Pre-ASN Invoice Check (Python).** Eight checks on each invoice against its PO before
the ASN goes out, with a plain English fix on every failed line. Run:
`cd 04-pre-asn-check && python pre_asn_check.py --data ../data`.

> Sixty seconds: an ASN rejection costs a day and a short GRN costs a claim, and both are
> avoidable, so this runs between invoice and ASN. Price against PO landing price, quantity
> against open quantity, master MRP against PO MRP, price against MRP, SKU on the PO, EAN
> present, header total against the line sum, GST against the HSN. Eighteen invoices, twelve
> failing, and each failure reads like an instruction, for example update MRP for this SKU
> from 799 to 889.

**5. Weekly Ops Digest (Python, automation).** One Monday action list per brand manager:
claims due with their claim-by date, POs expiring with stock unshipped, invoices that would
fail the ASN, master data to fix, and stock-out risks. Run:
`cd 05-weekly-ops-digest && python weekly_digest.py --data ../data --asof 2026-11-30`.

> Sixty seconds: the first four projects produce reports, and reports that nobody opens are
> worth nothing, so this turns all four into one short list per person, ordered by what
> expires soonest. GitHub Actions runs it every Monday morning and on every change, and the
> same workflow fails the build if any of the 75 answer-key findings goes missing.

**6. Auto-Replenishment Service (FastAPI).** Eighteen endpoints over one SQLite stock
ledger, running procure to pay and order to cash, with the rules from projects 2 and 4
imported and enforced at the point of writing. Run:
`cd 06-auto-replenishment && uvicorn app.main:app --reload`, docs at
`http://127.0.0.1:8000/docs`, one simulated day with `python jobs/run_day.py`, tests with
`python -m pytest tests -q`.

> Sixty seconds: the first five projects report on mistakes, this one refuses them. A SKU
> with landing price above MRP cannot be saved. An ASN above the PO open quantity cannot be
> raised. A sale order above free stock cannot allocate. A short GRN opens a claim dated
> seven working days out automatically, and accepted customer claims come off cash applied,
> so the collection number is right by construction. The rules are imported from projects 2
> and 4 rather than copied, so there is one definition of each rule in the repo. Seven
> acceptance tests, and the simulated day raises 6 POs for 16 SKUs below cover.

---

## Part C: nine questions

**1. Walk me through a PO from receipt to GRN. Where does it usually go wrong?**
The buyer sends a PO with SKU, quantity, landing price, MRP and an expiry date. I check it
against the item master first, because that is where it breaks: EAN, MRP and GST have to
agree before anything moves. The vendor confirms, sometimes for less than ordered. We
invoice exactly what is going on the truck, raise the ASN with the same lines, the buyer
receives, and the GRN tells us what was accepted. Then short claims, then payment. It goes
wrong in two places. Master data, which fails the ASN before dispatch, and the gap between
invoice and GRN, which becomes a claim after. My projects 2 and 4 sit on the first one and
my project 1 measures the second. Project 6 is the same flow as a service, so the rules
refuse the bad document instead of reporting it later: see
`06-auto-replenishment/README.md`.

**2. A GRN came back 20 units short. What do you check first and how do you claim it?**
First I check whether it is really short or a matching problem, because the two look
identical on a report. I compare invoiced quantity, ASN quantity and GRN accepted quantity
on the same EAN, check whether the 20 units landed on another line or another PO, and check
whether part of it is a rejection for damage rather than a shortfall. If it is genuinely
short, I value it at PO landing price, raise the claim with the invoice, the ASN and the
signed proof of delivery attached, and track it to close within about seven working days.
`01-po-to-grn-tracker/PO_to_GRN_Tracker.xlsx` shows the three quantities on one row and
costs the gap, and in `06-auto-replenishment` the GRN endpoint opens that claim with its
claim-by date on its own.

**3. An ASN was rejected for price difference. What are the three likely causes and the fix
for each?**
One, the buyer revised the PO after we invoiced, so the invoice carries the old landing
price: cancel and re-invoice against the revised PO. Two, the master is stale, usually MRP,
so the price is right but the MRP on the line does not match the PO: correct the item
master and re-raise. Three, tax, where the GST rate on the SKU does not match its HSN, so
the inclusive price differs even though the base price agrees: fix the rate on the master
against the HSN map. All three are checks C1, C3 and C8 in
`04-pre-asn-check/pre_asn_check.py`, and each failed line there prints the fix. In project 6
the first one is an acceptance test: `tests/test_t4_old_price_fails_c1.py`.

**4. The warehouse invoiced more than it shipped. What happens on the ASN and GRN, and how
do you correct it?**
The ASN carries the invoice lines, so it declares more than is on the truck. If the excess
is above the PO open quantity the ASN is rejected outright. If it fits the PO, the ASN
passes and the GRN comes back short by the difference, and the buyer raises a debit note for
the units they never received. The correction is a credit note for the gap, or cancelling
and re-invoicing at the true shipped quantity if nothing has been received yet, and the
stock has to be written back so the system does not keep showing goods that never left.
Project 6 refuses the half of this it can refuse: accepted plus rejected must equal
received, and only accepted units reach the stock ledger.

**5. The buyer revised a PO after the order was invoiced. What must change in the system?**
The PO revision is not a quiet update. The PO line changes, so the invoice against it is
wrong and has to be cancelled and re-raised at the revised landing price, quantity and MRP.
The item master has to be updated if the MRP moved, or the next invoice fails on MRP even
at the correct price. Any ASN already raised has to be cancelled with the invoice, because
the ASN is just the invoice declared early. Open quantity is recalculated from the revised
quantity, which changes the shortfall and the next replenishment. And the price change
feeds the claim value for anything already short. In project 6 that chain is the C1 test:
move the PO price after invoicing and the ASN is refused with the new expected price and
the instruction to re-price.

**6. How do you calculate fill rate and shortfall quantity? Show me on your sheet.**
Shortfall is invoiced quantity less accepted quantity, in units, and I value it at PO
landing price to get the claim amount. Fill rate is accepted quantity divided by PO
quantity, not divided by invoiced quantity, because if the vendor invoiced less than the PO
in the first place that is also a miss. On
`01-po-to-grn-tracker/PO_to_GRN_Tracker.xlsx` each PO line has ordered, invoiced, ASN and
accepted columns pulled with SUMIFS on PO number plus EAN, then short units, short value
and fill rate as three columns to the right, and the brand and vendor tabs roll the same
formula up so you can see which vendor is costing the most.

**7. What are the most common causes of master data gaps, and who fixes each one?**
New launches onboarded in a hurry, where EAN, dimensions and case pack are filled in later
and often never. Price revisions applied to the PO but not to the master, which is where
stale MRP comes from. Tax changes, where the HSN is updated and the GST rate is not. And
copy-paste onboarding, which is how two SKUs end up sharing one EAN. The brand or vendor
owns EAN, MRP, HSN and pack data because they print the pack and know the tax code.
Category operations owns landing price and case pack against the current PO terms. The
warehouse owns dimensions and weight, because they measure the carton. My
`02-sku-master-checker` output puts the owner's name on every gap for exactly this reason,
and writes each owner a note listing only their SKUs.

**8. A brand manager is not fixing their master data. How do you get it done without
authority over them?**
I make it small, specific and costed. Instead of a 300 row file I send six rows: the SKU,
the field, the current value, the value it should be, and what it blocks. Then I attach the
money, for example these four SKUs are on an open PO worth a certain amount and the ASN
will be rejected on Thursday, which turns it from admin into their problem. I give a date
and keep a short weekly list so the same name stops appearing without anyone needing to
escalate, and if it keeps slipping I take the ageing list to the forum where their boss is
already sitting, as a status report rather than a complaint. That is what
`05-weekly-ops-digest` does: one short list per owner, every Monday, ordered by what expires
first.

**9. You have 30 open POs and two hours. How do you decide which to work on first?**
By what I lose if I do nothing. First, anything with a deadline I cannot move: POs expiring
in the next few days with stock unshipped, and claims running out of their claim window,
because both go to zero rupees when the date passes. Second, the largest short value, since
twenty POs short by two units matter less than one short by two hundred. Third, anything
blocked before dispatch, master data gaps and invoices that will fail the ASN, because those
are cheap to fix now and expensive once goods have moved. Fourth, stock-out risk on the
fast movers. Everything else waits for tomorrow. The Action list tab in the tracker and the
digest are both sorted that way, so the first hour is decided before I open them.
