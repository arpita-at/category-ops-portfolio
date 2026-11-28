# Data pack (made-up)

All brands, vendors, SKUs, POs and invoices here are invented for practice. Nothing comes from a real company.

| File | Rows | Used by |
| --- | --- | --- |
| sku_master.csv | 300 SKUs, 3 brands (Toybox Co, Little Nest, Hearth & Home) | P2, P3, P4 |
| hsn_gst_map.csv | 6 HSN prefixes and their GST rate | P2, P4 |
| po_lines.csv | 20 POs, 150 lines (one SKU each) | P1, P3, P4 |
| invoice_lines.csv / invoice_headers.csv | 18 invoices | P1, P4 |
| asn_lines.csv | one ASN per invoice | P1, P3, P4 |
| grn_lines.csv | 136 GRN lines | P1 |
| sales_30d.csv / stock_on_hand.csv | 150 SKUs x 2 channels | P3 |
| answer_key.csv | 75 expected findings (P1 10, P2 40, P3 8, P4 17) | all |

The answer key assumes today is 30 Nov 2026. Check your output against it: every row should be found, and nothing else.
