"""Audit supplier quotes using exact identifiers and integer-cent arithmetic."""

import argparse
import csv
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import re
import sys


CATALOG_FIELDS = ("sku", "currency", "unit", "cost", "current_price")
QUOTE_FIELDS = (
    "supplier", "quote_id", "sku", "currency", "unit", "quote_amount", "price_basis", "unit_fee",
)


class InputError(ValueError):
    """An input needs correction before it can be compared."""


@dataclass(frozen=True)
class CatalogItem:
    position: int
    currency: str
    unit: str
    cost: int
    current: int


def read_records(path, expected):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            header = [field.strip() for field in next(reader, [])]
            if not header or "" in header or len(header) != len(set(header)):
                raise InputError(f"{Path(path).name}: missing, empty, or duplicate headers")
            missing = [field for field in expected if field not in header]
            if missing:
                raise InputError(f"{Path(path).name}: missing columns {', '.join(missing)}")
            indexes = [header.index(field) for field in expected]
            for number, row in enumerate(reader, start=2):
                if not any(field.strip() for field in row):
                    continue
                source = f"{Path(path).name}:record {number}"
                if len(row) != len(header):
                    raise InputError(f"{source}: wrong number of fields")
                values = [row[index].strip() for index in indexes]
                if not all(values):
                    raise InputError(f"{source}: required field is blank")
                fields = dict(zip(expected, values))
                if not re.fullmatch(r"[A-Z]{3}", fields["currency"]):
                    raise InputError(f"{source}: currency must be a three-letter uppercase code")
                yield number, source, fields
        except csv.Error as exc:
            raise InputError(f"{Path(path).name}: malformed CSV at line {reader.line_num}") from exc


def cents(value, label, *, allow_zero=False):
    if not re.fullmatch(r"[0-9]{1,12}(\.[0-9]{1,2})?", value):
        raise InputError(f"{label}: use a plain nonnegative decimal with up to two fractional digits")
    whole, _, fraction = value.partition(".")
    amount = int(whole) * 100 + int(fraction.ljust(2, "0"))
    if not allow_zero and amount == 0:
        raise InputError(f"{label}: must be greater than zero")
    return amount


def money(amount):
    return f"{amount // 100}.{amount % 100:02d}"


def price_floor(cost, basis_points):
    denominator = 10_000 - basis_points
    return (cost * 10_000 + denominator - 1) // denominator


def margin(price, cost):
    value = Decimal(100 * (price - cost)) / Decimal(price)
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def read_catalog(path):
    catalog = {}
    for number, source, fields in read_records(path, CATALOG_FIELDS):
        sku = fields["sku"]
        if sku in catalog:
            raise InputError(f"{source}: duplicate SKU, first seen in record {catalog[sku].position}")
        catalog[sku] = CatalogItem(
            number,
            fields["currency"],
            fields["unit"],
            cents(fields["cost"], f"{source} cost"),
            cents(fields["current_price"], f"{source} current_price"),
        )
    return catalog


def assess_quote(item, quote_currency, quote_unit, net, basis_points):
    if item is None:
        return "UNKNOWN_SKU"
    if item.currency != quote_currency:
        return "CURRENCY_MISMATCH"
    if item.unit != quote_unit:
        return "UNIT_MISMATCH"
    if net <= 0:
        return "NONPOSITIVE_BASE"
    if net < price_floor(item.cost, basis_points):
        return "BELOW_FLOOR"
    return "MEETS_FLOOR"


def audit(catalog_path, quotes_path, basis_points):
    catalog = read_catalog(catalog_path)
    quote_results = []
    lowest = {}
    seen = {}

    for number, source, fields in read_records(quotes_path, QUOTE_FIELDS):
        supplier, quote_id, sku = (fields[field] for field in ("supplier", "quote_id", "sku"))
        identity = supplier, quote_id, sku
        if identity in seen:
            raise InputError(f"{source}: duplicate quote line, first seen in record {seen[identity]}")
        seen[identity] = number
        quoted = cents(fields["quote_amount"], f"{source} quote_amount")
        fee = cents(fields["unit_fee"], f"{source} unit_fee", allow_zero=True)
        basis = fields["price_basis"]
        if basis not in ("base", "fee_included"):
            raise InputError(f"{source}: price_basis must be base or fee_included")
        net = quoted - fee if basis == "fee_included" else quoted
        item = catalog.get(sku)
        status = assess_quote(item, fields["currency"], fields["unit"], net, basis_points)
        comparable = status in ("MEETS_FLOOR", "BELOW_FLOOR")
        entry = {
            "record": number,
            **fields,
            "quote_amount": money(quoted),
            "unit_fee": money(fee),
            "comparable_base": money(net) if comparable else None,
            "margin_at_base_percent": margin(net, item.cost) if comparable else None,
            "status": status,
        }
        quote_results.append(entry)
        if comparable:
            previous = lowest.get(sku)
            if previous is None or net < previous[0]:
                lowest[sku] = (net, [number])
            elif net == previous[0]:
                previous[1].append(number)

    item_results = []
    for sku, item in catalog.items():
        floor = price_floor(item.cost, basis_points)
        offer, records = lowest.get(sku, (None, []))
        if offer is None:
            comparison = "NO_COMPARABLE_QUOTE"
        elif item.current <= offer:
            comparison = "AT_OR_BELOW_LOWEST_QUOTE"
        else:
            comparison = "ABOVE_LOWEST_QUOTE"
        item_results.append({
            "record": item.position,
            "sku": sku,
            "currency": item.currency,
            "unit": item.unit,
            "cost": money(item.cost),
            "current_price": money(item.current),
            "current_margin_percent": margin(item.current, item.cost),
            "margin_floor": money(floor),
            "current_floor_status": "BELOW_FLOOR" if item.current < floor else "MEETS_FLOOR",
            "lowest_comparable": money(offer) if offer is not None else None,
            "lowest_quote_records": records,
            "comparison": comparison,
        })
    return {
        "minimum_margin_percent": money(basis_points),
        "items": item_results,
        "quotes": quote_results,
    }


def main():
    parser = argparse.ArgumentParser(description="Audit per-unit supplier quotes and margin floors.")
    parser.add_argument("catalog_csv", type=Path)
    parser.add_argument("quotes_csv", type=Path)
    parser.add_argument("--minimum-margin", required=True, metavar="PERCENT")
    args = parser.parse_args()
    try:
        basis_points = cents(args.minimum_margin, "minimum margin percent", allow_zero=True)
        if basis_points >= 10_000:
            raise InputError("minimum margin percent must be less than 100")
        report = audit(args.catalog_csv, args.quotes_csv, basis_points)
    except (InputError, OSError, UnicodeError) as exc:
        print(f"quote audit: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
