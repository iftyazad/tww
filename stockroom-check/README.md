# Stockroom Check

A local CSV tool for checking what arrived at the warehouse and what changed
between stock exports.

Run the commands below from this directory with Python 3.10 or later. The tool
uses the Python standard library and reads files from your machine. All example
data is fictional.

## Receiving audit

```sh
python -m stockroom_check receive examples/expected.csv examples/received.csv -o receiving.csv
```

| Order line | Expected SKU | Received SKU | Expected | Received | Status |
| --- | --- | --- | ---: | ---: | --- |
| PO-104 / 01 | 000184 | 000184 | 12 | 12 | MATCHED |
| PO-104 / 02 | 000271 | 000271 | 10 | 6 | SHORT |
| PO-104 / 03 | 000512 | 000512 | 4 | 5 | OVER |
| PO-104 / 02 | 000271 | 000272 | | 4 | SKU_MISMATCH |
| PO-999 / 01 | | 000857 | | 2 | UNKNOWN_ORDER_LINE |

Order line 01 splits across two bins. The last row of the receipt file repeats a
receipt event from an earlier export. The report counts that event once and records
the bin split as `{"A-01": 7, "A-03": 5}`. Line 02 remains short by four units
because SKU `000272` belongs on its own exception row.

| Input | Required columns | Unique key |
| --- | --- | --- |
| Expected | `order_id,order_line,sku,quantity` | Order ID and order line |
| Received | `receipt_id,receipt_line,order_id,order_line,sku,quantity,bin` | Receipt ID and receipt line |

Stockroom Check matches the order ID, order line, and SKU exactly after trimming
surrounding whitespace. Identifiers are case-sensitive text. Give each physical bin
movement its own receipt line. Receiving quantities must be positive whole numbers.

A repeat of a receipt ID and line counts once when all required fields agree,
including the bin. Conflicting copies stop the audit with both source line numbers.
The report includes expected quantity once per order line. Exception rows have
blank expected quantity and variance cells. Received quantity includes each accepted
receipt event once across the full report.

Use `--strict` to return exit code `1` when review is needed. The command still
writes the report.

## Inventory snapshot comparison

```sh
python -m stockroom_check compare examples/stock-before.csv examples/stock-after.csv -o stock-changes.csv
```

Both files take `warehouse,sku,quantity`, with one row per warehouse and SKU.
A zero balance and an omitted row have different meanings. A move from 9 to 0
produces `DECREASED` with a change of `-9`. A missing record produces `REMOVED`
with the current quantity and change left blank. New records are `ADDED`.
Unchanged rows are omitted. Compare snapshots with the same scope, since a changed
warehouse filter also appears as added or removed records.

## CSV and exit codes

- Use UTF-8 CSV. A BOM, extra named columns, and blank rows are accepted.
- Import identifier columns as **Text** in spreadsheet software to preserve leading
  zeros. Strings beginning with a formula marker receive a leading apostrophe in
  exported cells. Quantity and variance cells are still numeric.
- Omit `-o` to write to stdout. With `-o`, a successful run replaces the selected
  report atomically. The output cannot point to either input.
- Exit `0` means a report was produced. Exit `1` means the receiving audit ran in
  strict mode and found discrepancies. Exit `2` means invalid arguments, invalid
  input, or an I/O error.

## Receiving-audit skill

The [skill](skills/audit-warehouse-receiving/SKILL.md) guides an agent through
mapping exports, running the audit, and preparing an exception handoff. It also
covers the case where the source is missing the fields needed for an exact match.

## Supplier-quote skill

Use [Audit Supplier Quotes](skills/audit-supplier-quotes/SKILL.md) to compare
offers against a catalog, reconcile quoted fees, and flag prices below a chosen
gross-margin floor. It runs locally and keeps a record for every submitted quote.

```sh
cd skills/audit-supplier-quotes
python scripts/audit_quotes.py examples/catalog.csv examples/quotes.csv --minimum-margin 25
```

In the fictional example, two suppliers reach the same base price even though
only one quote includes a fee. The report preserves both references and flags
offers that use a different unit or currency.

## Tests

```sh
python -m unittest discover -s tests -v
```

[MIT license](LICENSE)
