---
name: audit-supplier-quotes
description: Compare supplier quotes against a catalog using exact item matches, a common per-unit price basis, and a user-specified gross-margin floor. Use when asked to review a quote sheet, normalize included charges, check pricing gaps, or identify items that need manual review.
---

# Audit Supplier Quotes

1. Identify the current catalog and the quote exports for this run. Confirm the comparable offer field, the currency, the unit of measure, and whether the stated amount includes a per-unit fee. Keep invoices, supplier cost, list price, and estimates distinct from offers. Verify the requested minimum gross margin before calculating a floor.
2. Match exact item identities. If a supplier uses a different identifier, use a documented cross-reference and confirm the full product variant before mapping it. Keep unresolved identities and unverified quote bases out of the comparison and list them in the handoff.
3. Prepare the two CSVs using [the input contract](references/csv-format.md). Preserve leading zeros and keep source row numbers through any export mapping. Run the [bundled audit](scripts/audit_quotes.py) from this skill's directory.

   ```sh
   python scripts/audit_quotes.py catalog.csv quotes.csv --minimum-margin 25 > quote-audit.json
   ```

   The example percentage is fictional. Use the requested rate for a live review.

4. Read the catalog results and the quote-level audit. Report missing matches, invalid offers, current prices below the floor, and offers below the floor as separate findings. Review exact ties and keep all equally low quote references. If a catalog item has no comparable quote, leave the competitive conclusion open.
5. Check that every submitted quote has an audit outcome, every catalog row has a result, and every quoted comparison uses the same unit and currency. Keep the original exports and the recorded margin input alongside the report. Deliver findings for review before any catalog prices are changed.
