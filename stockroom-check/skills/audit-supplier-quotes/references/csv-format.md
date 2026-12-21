# Input and report format

Both inputs are UTF-8 CSVs with a header. A BOM and extra named columns are accepted.
Use decimal amounts with at most two fractional digits and omit currency symbols
and thousands separators. Each amount is for one unit of the stated measure.

| File | Required fields | Row identity |
| --- | --- | --- |
| Catalog | `sku,currency,unit,cost,current_price` | `sku` |
| Quotes | `supplier,quote_id,sku,currency,unit,quote_amount,price_basis,unit_fee` | `supplier,quote_id,sku` |

Use the same text identifier for the same verified product variant. Text identifiers
are case-sensitive after trimming outside whitespace. Use a three-letter uppercase
currency code for a currency with two decimal places. The tool compares exact units
of measure and currencies. Normalize any conversions upstream and document them.

Enter positive catalog costs, current prices, and quote amounts. The fee may be
zero if the source confirms it. Use `base` if the fee is outside the quoted amount
and `fee_included` if it is inside. The audit subtracts a fee from an inclusive
quote exactly once. Never substitute zero for an unconfirmed charge. Record
unresolved lines in the handoff and supply only verified price bases to the script.

The margin floor is cost divided by one minus the target gross margin, rounded
up to the next cent when necessary. The report contains one entry per catalog row
and per quote submitted, with source record numbers. Quote amounts below the
floor stay visible with their own flag. The lowest comparable amount may be below
the floor, and every quote tied at that amount is identified.

| Catalog result | Meaning |
| --- | --- |
| `NO_COMPARABLE_QUOTE` | The submitted quotes yield no comparable amount. |
| `AT_OR_BELOW_LOWEST_QUOTE` | The current price is at or below the lowest comparable amount. |
| `ABOVE_LOWEST_QUOTE` | The current price is above the lowest comparable amount. |

Read `current_floor_status` separately from the competitive result. A current price
can be at or below competing quotes and also fall below the selected margin floor.
Money is serialized as decimal strings so trailing zeros and cent precision survive
the export. The script emits JSON to stdout. Input errors go to stderr and return
exit code 2 without a partial JSON report.
