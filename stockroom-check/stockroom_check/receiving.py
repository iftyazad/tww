from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path

from .csv_files import Cell, InputError, quantity, read_rows

PLAN_COLUMNS = ("order_id", "order_line", "sku", "quantity")
RECEIPT_COLUMNS = ("receipt_id", "receipt_line", *PLAN_COLUMNS, "bin")
REPORT_COLUMNS = (
    "order_id", "order_line", "expected_sku", "received_sku", "expected_qty",
    "received_qty", "variance", "status", "receipt_lines", "bin_quantities",
)

LineKey = tuple[str, str]


@dataclass(frozen=True)
class Receipt:
    order: LineKey
    sku: str
    quantity: int
    bin: str


@dataclass
class ReceivingReport:
    rows: list[tuple[Cell, ...]]
    differences: int
    repeated_receipts: int


def read_plan(path: Path) -> dict[LineKey, tuple[str, int]]:
    plan = {}
    seen_at = {}
    for line, fields in read_rows(path, PLAN_COLUMNS):
        key = fields["order_id"], fields["order_line"]
        if key in plan:
            raise InputError(
                f"{path.name}:{line}: duplicate order line (first seen at line {seen_at[key]})"
            )
        plan[key] = fields["sku"], quantity(fields["quantity"], path, line)
        seen_at[key] = line
    return plan


def read_receipts(path: Path) -> tuple[list[Receipt], int]:
    events: dict[LineKey, tuple[Receipt, int]] = {}
    repeated = 0
    for line, fields in read_rows(path, RECEIPT_COLUMNS):
        key = fields["receipt_id"], fields["receipt_line"]
        receipt = Receipt(
            order=(fields["order_id"], fields["order_line"]),
            sku=fields["sku"],
            quantity=quantity(fields["quantity"], path, line),
            bin=fields["bin"],
        )
        if key in events:
            previous, previous_line = events[key]
            if previous != receipt:
                raise InputError(
                    f"{path.name}:{line}: conflicting receipt line "
                    f"(first seen at line {previous_line})"
                )
            repeated += 1
            continue
        events[key] = receipt, line
    return [receipt for receipt, _ in events.values()], repeated


def bin_summary(receipts: list[Receipt]) -> str:
    totals: Counter[str] = Counter()
    for receipt in receipts:
        totals[receipt.bin] += receipt.quantity
    return json.dumps(totals, sort_keys=True, ensure_ascii=False)


def audit(plan_path: Path, receipt_path: Path) -> ReceivingReport:
    plan = read_plan(plan_path)
    receipts, repeated = read_receipts(receipt_path)
    groups: dict[tuple[LineKey, str], list[Receipt]] = defaultdict(list)
    for receipt in receipts:
        groups[receipt.order, receipt.sku].append(receipt)

    differences = 0
    rows: list[tuple[Cell, ...]] = []
    for order, (expected_sku, expected) in sorted(plan.items()):
        matched = groups.pop((order, expected_sku), [])
        actual = sum(receipt.quantity for receipt in matched)
        variance = actual - expected
        status = "MATCHED"
        if variance < 0:
            status = "SHORT"
        elif variance > 0:
            status = "OVER"
        differences += variance != 0
        rows.append((
            *order, expected_sku, expected_sku if matched else "", expected, actual,
            variance, status, len(matched), bin_summary(matched),
        ))

    for (order, sku), unmatched in sorted(groups.items()):
        if order in plan:
            expected_sku, _ = plan[order]
            status = "SKU_MISMATCH"
        else:
            expected_sku = ""
            status = "UNKNOWN_ORDER_LINE"
        differences += 1
        rows.append((
            *order, expected_sku, sku, "", sum(receipt.quantity for receipt in unmatched),
            "", status, len(unmatched), bin_summary(unmatched),
        ))
    return ReceivingReport(rows, differences, repeated)
