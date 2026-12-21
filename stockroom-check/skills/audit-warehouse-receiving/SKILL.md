---
name: audit-warehouse-receiving
description: Reconcile warehouse receiving against an expected-order export and produce a line-level exception report. Use when asked to check shortages, overages, substitutions, repeat receipts, or quantities split across bins.
---

# Audit warehouse receiving

1. Identify the expected-order export and the physical receiving export. Keep source files and quantity units intact. Map the expected rows to `order_id,order_line,sku,quantity` and the receiving rows to `receipt_id,receipt_line,order_id,order_line,sku,quantity,bin`. Import identifiers as text and retain leading zeros.
2. Check that every planned line has a stable reference and every receipt event has a stable receipt ID and line. Preserve separate events for the same SKU and quantities in separate bins. If an identifier, bin, or unit conversion is ambiguous, list the affected source rows for review before attempting to match them. Use a cross-reference only when the user supplies or confirms it.
3. From the Stockroom Check project folder, run `python -m stockroom_check receive expected.csv received.csv --strict -o receiving-review.csv`. Exit 1 means the report contains differences. Exit 2 means the run failed. Resolve conflicting receipt IDs against the source export before rerunning.
4. Verify that the report's expected quantity sums to the planned quantity and that received quantity sums to unique receipt events, including mismatches and unknown lines. Within each report row, verify that the sum of `bin_quantities` equals received quantity. Report discrepancies by order line with both SKU fields, quantity, and affected bins.
5. Hand back the review report and a short count by status. Keep source records local and leave posted inventory adjustments to the warehouse operator.
