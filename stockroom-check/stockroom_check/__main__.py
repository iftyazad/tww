import argparse
from pathlib import Path
import sys

from . import receiving, snapshots
from .csv_files import InputError, write_csv, write_report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m stockroom_check",
        description="Check incoming stock against a packing plan or compare inventory CSVs.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    audit = commands.add_parser("receive", help="reconcile planned and received quantities")
    audit.add_argument("plan", type=Path, help="one row per expected order line")
    audit.add_argument("receipts", type=Path, help="one row per receipt event")
    audit.add_argument("--strict", action="store_true", help="exit 1 if discrepancies are found")
    compare = commands.add_parser("compare", help="compare inventory snapshots by warehouse and SKU")
    compare.add_argument("previous", type=Path)
    compare.add_argument("current", type=Path)
    for command in (audit, compare):
        command.add_argument(
            "-o", "--output", type=Path, help="write or replace this report CSV (default: stdout)"
        )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        if args.command == "receive":
            sources = args.plan, args.receipts
            report = receiving.audit(*sources)
            columns, rows = receiving.REPORT_COLUMNS, report.rows
            if report.repeated_receipts:
                print(
                    f"Ignored {report.repeated_receipts} repeated receipt row(s).",
                    file=sys.stderr,
                )
            status = int(args.strict and report.differences > 0)
        else:
            sources = args.previous, args.current
            columns, rows = snapshots.REPORT_COLUMNS, snapshots.compare(*sources)
            status = 0
        if args.output:
            write_report(args.output, sources, columns, rows)
        else:
            sys.stdout.reconfigure(encoding="utf-8", newline="")
            write_csv(sys.stdout, columns, rows)
    except UnicodeError as exc:
        print(f"stockroom-check: UTF-8 error: {exc.reason}", file=sys.stderr)
        return 2
    except (InputError, OSError, RuntimeError) as exc:
        print(f"stockroom-check: {exc}", file=sys.stderr)
        return 2
    return status


if __name__ == "__main__":
    raise SystemExit(main())
