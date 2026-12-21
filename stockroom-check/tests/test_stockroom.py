import csv
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from stockroom_check import receiving, snapshots
from stockroom_check.csv_files import InputError, write_csv

PROJECT = Path(__file__).resolve().parents[1]
PLAN_HEADER = ",".join(receiving.PLAN_COLUMNS) + "\n"
RECEIPT_HEADER = ",".join(receiving.RECEIPT_COLUMNS) + "\n"
STOCK_HEADER = ",".join(snapshots.INPUT_COLUMNS) + "\n"


class StockroomTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)

    def source(self, name, contents):
        path = self.work / name
        path.write_text(contents, encoding="utf-8")
        return path

    def receiving_files(self, planned, received):
        return (
            self.source("expected.csv", PLAN_HEADER + planned),
            self.source("received.csv", RECEIPT_HEADER + received),
        )

    def command(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "stockroom_check", *map(str, args)],
            cwd=PROJECT, capture_output=True, text=True, check=False,
        )

    def test_sample_audit_balances_plan_receipts_and_bins(self):
        report = receiving.audit(PROJECT / "examples/expected.csv", PROJECT / "examples/received.csv")
        rows = [dict(zip(receiving.REPORT_COLUMNS, row)) for row in report.rows]
        self.assertEqual(
            [row["status"] for row in rows],
            ["MATCHED", "SHORT", "OVER", "SKU_MISMATCH", "UNKNOWN_ORDER_LINE"],
        )
        self.assertEqual(rows[0]["expected_sku"], "000184")
        self.assertEqual(rows[0]["bin_quantities"], '{"A-01": 7, "A-03": 5}')
        self.assertEqual(rows[1]["variance"], -4)
        self.assertEqual(rows[3]["received_sku"], "000272")
        self.assertEqual(rows[3]["expected_qty"], "")
        self.assertEqual(sum(row["expected_qty"] or 0 for row in rows), 26)
        self.assertEqual(sum(row["received_qty"] for row in rows), 29)
        for row in rows:
            total = sum(json.loads(row["bin_quantities"]).values())
            self.assertEqual(total, row["received_qty"])
        self.assertEqual(report.repeated_receipts, 1)
        self.assertEqual(report.differences, 4)

    def test_same_sku_on_two_order_lines_stays_separate(self):
        plan, receipts = self.receiving_files("P,01,0007,3\nP,02,0007,2\n", "R,1,P,02,0007,2,A\n")
        report = receiving.audit(plan, receipts)
        self.assertEqual(report.rows[0][5:8], (0, -3, "SHORT"))
        self.assertEqual(report.rows[1][5:8], (2, 0, "MATCHED"))

    def test_equal_quantity_with_different_bin_is_a_conflicting_event(self):
        plan, receipts = self.receiving_files(
            "P,01,0007,3\n", "R,1,P,01,0007,3,A\nR,1,P,01,0007,3,B\n",
        )
        with self.assertRaisesRegex(InputError, r"received.csv:3.+first seen at line 2"):
            receiving.audit(plan, receipts)

    def test_duplicate_planned_line_is_invalid(self):
        plan, receipts = self.receiving_files("P,01,0007,2\nP,01,0008,2\n", "")
        with self.assertRaisesRegex(InputError, "duplicate order line"):
            receiving.audit(plan, receipts)

    def test_quantity_must_be_a_positive_integer_when_receiving(self):
        for value in ("2.5", "2.0", "-1", "0", "１２"):
            with self.subTest(value=value):
                plan, receipts = self.receiving_files(f"P,01,0007,{value}\n", "")
                with self.assertRaisesRegex(InputError, "quantity must"):
                    receiving.audit(plan, receipts)

    def test_accepts_bom_and_extra_columns_preserving_identifier_text(self):
        plan = self.source("expected.csv", "\ufefforder_line,quantity,sku,order_id,ignored\n01,3, 0008 ,P,x\n")
        receipts = self.source("received.csv", RECEIPT_HEADER + "\nR,1,P,01,0008,3,A\n")
        row = receiving.audit(plan, receipts).rows[0]
        self.assertEqual(row[:8], ("P", "01", "0008", "0008", 3, 3, 0, "MATCHED"))

    def test_missing_column_duplicate_header_and_bad_rows_are_rejected(self):
        receipts = self.source("received.csv", RECEIPT_HEADER)
        for raw, error in (
            ("order_id,order_line,sku\n", "missing columns"),
            ("order_id,order_line,sku,quantity,sku\n", "duplicate column"),
            (PLAN_HEADER + "P,01,0008,2,extra\n", "wrong number"),
            (PLAN_HEADER + "P,01,,2\n", "required field"),
            (PLAN_HEADER + 'P,01,"0008,2\n', "malformed CSV"),
        ):
            with self.subTest(error=error):
                plan = self.source("expected.csv", raw)
                with self.assertRaisesRegex(InputError, error):
                    receiving.audit(plan, receipts)

    def test_sample_snapshot_distinguishes_zero_and_absence(self):
        results = snapshots.compare(
            PROJECT / "examples/stock-before.csv", PROJECT / "examples/stock-after.csv",
        )
        self.assertEqual(results, [
            ("North", "000271", 9, 0, -9, "DECREASED"),
            ("South", "000184", 4, 7, 3, "INCREASED"),
            ("South", "000512", 8, "", "", "REMOVED"),
            ("South", "000719", "", 5, "", "ADDED"),
        ])

    def test_duplicate_snapshot_key_is_invalid(self):
        prior = self.source("previous.csv", STOCK_HEADER + "North,0008,0\nNorth,0008,0\n")
        current = self.source("current.csv", STOCK_HEADER)
        with self.assertRaisesRegex(InputError, "duplicate warehouse and SKU"):
            snapshots.compare(prior, current)

    def test_formula_like_strings_are_written_as_text(self):
        stream = io.StringIO(newline="")
        write_csv(stream, ("a", "b", "c", "d", "e"), [("=2+2", "+01", "@abc", -9, "0008")])
        self.assertEqual(
            list(csv.reader(io.StringIO(stream.getvalue())))[1],
            ["'=2+2", "'+01", "'@abc", "-9", "0008"],
        )

    def test_cli_strict_reports_discrepancies_and_writes_file(self):
        plan, receipts = self.receiving_files("P,01,0007,3\n", "")
        output = self.work / "audit.csv"
        result = self.command("receive", plan, receipts, "--strict", "-o", output)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("SHORT", output.read_text(encoding="utf-8"))
        self.assertEqual(result.stdout, "")
        self.assertEqual(self.command("receive", plan, receipts).returncode, 0)

    def test_cli_malformed_input_does_not_replace_existing_report(self):
        plan, receipts = self.receiving_files("P,01,0007,bad\n", "")
        output = self.source("audit.csv", "prior report\n")
        result = self.command("receive", plan, receipts, "-o", output)
        self.assertEqual(result.returncode, 2)
        self.assertIn("expected.csv:2", result.stderr)
        self.assertEqual(output.read_text(encoding="utf-8"), "prior report\n")

    def test_cli_refuses_to_replace_an_input(self):
        plan, receipts = self.receiving_files("P,1,0007,3\n", "")
        original = plan.read_bytes()
        result = self.command("receive", plan, receipts, "-o", plan)
        self.assertEqual(result.returncode, 2)
        self.assertIn("points to an input", result.stderr)
        self.assertEqual(plan.read_bytes(), original)

    def test_cli_run_with_empty_snapshots_writes_header(self):
        prior = self.source("previous.csv", STOCK_HEADER)
        current = self.source("current.csv", STOCK_HEADER)
        result = self.command("compare", prior, current)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(list(csv.reader(io.StringIO(result.stdout))), [list(snapshots.REPORT_COLUMNS)])

    def test_cli_refuses_a_directory_as_report_path(self):
        plan, receipts = self.receiving_files("P,1,0007,3\n", "")
        result = self.command("receive", plan, receipts, "-o", self.work)
        self.assertEqual(result.returncode, 2)
        self.assertIn("must be a regular file", result.stderr)
        self.assertTrue(self.work.is_dir())
