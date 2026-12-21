from pathlib import Path

from .csv_files import Cell, InputError, quantity, read_rows

INPUT_COLUMNS = ("warehouse", "sku", "quantity")
REPORT_COLUMNS = ("warehouse", "sku", "previous_qty", "current_qty", "change", "status")
StockKey = tuple[str, str]


def read_snapshot(path: Path) -> dict[StockKey, int]:
    result = {}
    seen_at = {}
    for line, fields in read_rows(path, INPUT_COLUMNS):
        key = fields["warehouse"], fields["sku"]
        if key in result:
            raise InputError(
                f"{path.name}:{line}: duplicate warehouse and SKU "
                f"(first seen at line {seen_at[key]})"
            )
        result[key] = quantity(fields["quantity"], path, line, allow_zero=True)
        seen_at[key] = line
    return result


def compare(previous: Path, current: Path) -> list[tuple[Cell, ...]]:
    before = read_snapshot(previous)
    after = read_snapshot(current)
    rows: list[tuple[Cell, ...]] = []
    for key in sorted(before.keys() | after.keys()):
        old = before.get(key)
        new = after.get(key)
        if old is None:
            rows.append((*key, "", after[key], "", "ADDED"))
        elif new is None:
            rows.append((*key, old, "", "", "REMOVED"))
        elif old != new:
            status = "INCREASED" if new > old else "DECREASED"
            rows.append((*key, old, new, new - old, status))
    return rows
