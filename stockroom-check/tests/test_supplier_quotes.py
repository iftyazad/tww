import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SKILL = Path(__file__).resolve().parents[1] / "skills" / "audit-supplier-quotes"
CATALOG_HEADER = "sku,currency,unit,cost,current_price\n"
QUOTE_HEADER = "supplier,quote_id,sku,currency,unit,quote_amount,price_basis,unit_fee\n"


def run_tool(catalog, quotes, *options):
    return subprocess.run(
        [sys.executable, "-B", str(SKILL / "scripts/audit_quotes.py"), str(catalog), str(quotes), *options],
        check=False, capture_output=True, text=True,
    )


class SupplierQuoteTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.catalog = Path(directory.name) / "catalog.csv"
        self.quotes = Path(directory.name) / "quotes.csv"

    def inputs(self, catalog_rows, quote_rows):
        self.catalog.write_text(CATALOG_HEADER + catalog_rows, encoding="utf-8")
        self.quotes.write_text(QUOTE_HEADER + quote_rows, encoding="utf-8")

    def audit(self, percent="25"):
        return run_tool(self.catalog, self.quotes, "--minimum-margin", percent)

    def test_public_example_normalizes_fees_and_keeps_ties(self):
        result = run_tool(
            SKILL / "examples/catalog.csv", SKILL / "examples/quotes.csv", "--minimum-margin", "25",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(len(report["items"]), 4)
        self.assertEqual(len(report["quotes"]), 7)
        self.assertEqual(report["items"][0]["sku"], "0007")
        self.assertEqual(report["items"][0]["margin_floor"], "13.34")
        self.assertEqual(report["items"][0]["lowest_comparable"], "13.50")
        self.assertEqual(report["items"][0]["lowest_quote_records"], [2, 3])
        self.assertEqual(report["items"][1]["current_floor_status"], "BELOW_FLOOR")
        self.assertEqual(report["items"][2]["comparison"], "NO_COMPARABLE_QUOTE")
        self.assertEqual(report["items"][2]["lowest_quote_records"], [])
        self.assertEqual([q["status"] for q in report["quotes"]], [
            "MEETS_FLOOR", "MEETS_FLOOR", "BELOW_FLOOR", "UNIT_MISMATCH",
            "CURRENCY_MISMATCH", "UNKNOWN_SKU", "NONPOSITIVE_BASE",
        ])
        self.assertEqual(report["quotes"][2]["comparable_base"], "17.25")
        self.assertEqual(report["quotes"][2]["margin_at_base_percent"], "18.84")

    def test_replacement_of_lowest_offer_clears_earlier_ties(self):
        self.inputs("0007,USD,EA,10,15\n", (
            "Example,1,0007,USD,EA,14,base,0\n"
            "Example,2,0007,USD,EA,14,base,0\n"
            "Example,3,0007,USD,EA,13,base,0\n"
            "Example,4,0007,USD,EA,13,base,0\n"
        ))
        result = self.audit()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["items"][0]["lowest_quote_records"], [4, 5])
        self.assertEqual(report["items"][0]["lowest_comparable"], "13.00")

    def test_identity_strings_are_exact(self):
        self.inputs("0A7,USD,EA,10,15\n", (
            "Example,1,A7,USD,EA,12,base,0\n"
            "Example,2,0a7,USD,EA,12,base,0\n"
        ))
        result = self.audit()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["items"][0]["comparison"], "NO_COMPARABLE_QUOTE")
        self.assertEqual([q["status"] for q in report["quotes"]], ["UNKNOWN_SKU", "UNKNOWN_SKU"])

    def test_zero_and_fractional_margin_floors(self):
        self.inputs("A,USD,EA,7.01,7.01\n", "")
        result = self.audit("0.01")
        self.assertEqual(result.returncode, 0, result.stderr)
        item = json.loads(result.stdout)["items"][0]
        self.assertEqual(item["comparison"], "NO_COMPARABLE_QUOTE")
        self.assertEqual(item["margin_floor"], "7.02")
        self.assertEqual(item["current_floor_status"], "BELOW_FLOOR")
        result = self.audit("0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["items"][0]["margin_floor"], "7.01")

    def test_duplicates_are_errors_without_partial_report(self):
        plan = "A,USD,EA,7.01,7.01\n"
        quote = "Example,1,A,USD,EA,12,base,0\n"
        for catalog, quotes, reason in [
            (plan * 2, quote, "duplicate SKU"),
            (plan, quote * 2, "duplicate quote line"),
        ]:
            with self.subTest(reason=reason):
                self.inputs(catalog, quotes)
                result = self.audit()
                self.assertEqual(result.returncode, 2)
                self.assertIn(reason, result.stderr)
                self.assertEqual(result.stdout, "")

    def test_invalid_amount_basis_and_missing_fee_are_errors(self):
        for quote, reason in [
            ("Example,1,A,USD,EA,12.345,base,0\n", "quote_amount"),
            ("Example,1,A,USD,EA,12,unknown,0\n", "price_basis"),
            ("Example,1,A,USD,EA,12,base,\n", "required field"),
        ]:
            with self.subTest(reason=reason):
                self.inputs("A,USD,EA,7.01,7.01\n", quote)
                result = self.audit()
                self.assertEqual(result.returncode, 2)
                self.assertIn(reason, result.stderr)
                self.assertEqual(result.stdout, "")

    def test_margin_must_be_provided_and_below_one_hundred(self):
        self.inputs("A,USD,EA,7.01,7.01\n", "")
        self.assertEqual(run_tool(self.catalog, self.quotes).returncode, 2)
        result = self.audit("100")
        self.assertEqual(result.returncode, 2)
        self.assertIn("must be less than 100", result.stderr)


if __name__ == "__main__":
    unittest.main()
