import contextlib
import io
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import expense_tracker  # noqa: E402


SAMPLE_CSV = (
    "date,category,amount,note\n"
    "2022-12-28,shipping,18.40,Outbound pair\n"
    "2022-12-31,packaging,9.85,Boxes and tape\n"
    "2023-01-03,marketplace-fees,41.60,Marketplace fee\n"
    "2023-01-12,shipping,22.00,Return label\n"
    "2023-01-20,packaging,12.50,Bubble mailers\n"
)


class ExpenseTrackerTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.path = Path(self.tempdir.name) / "expenses.csv"

    def test_missing_file_is_empty(self):
        self.assertEqual(expense_tracker.load_expenses(self.path), [])
        self.assertEqual(expense_tracker.monthly_summaries([]), [])

    def test_add_normalizes_category_and_persists(self):
        expenses = []
        expense = expense_tracker.add_expense(
            expenses, "18.40", "  Shipping  ", "2022-12-28", "Outbound pair"
        )
        expense_tracker.save_expenses(self.path, expenses)
        self.assertEqual(expense["category"], "shipping")
        self.assertEqual(expense["amount"], Decimal("18.40"))
        reloaded = expense_tracker.load_expenses(self.path)
        self.assertEqual(reloaded, expenses)

    def test_default_date_is_today(self):
        expenses = []
        expense = expense_tracker.add_expense(expenses, "5", "coffee")
        self.assertEqual(expense["date"], date.today().isoformat())

    def test_amount_rounds_half_up_to_cents(self):
        expenses = []
        expense = expense_tracker.add_expense(
            expenses, "10.005", "supplies", "2023-01-01"
        )
        self.assertEqual(expense["amount"], Decimal("10.01"))
        expense_tracker.save_expenses(self.path, expenses)
        self.assertIn("10.01", self.path.read_text(encoding="utf-8"))

    def test_invalid_amounts_are_rejected(self):
        for bad_amount in ("0", "-3.50", "abc", ""):
            with self.subTest(bad_amount=bad_amount):
                with self.assertRaises(ValueError):
                    expense_tracker.add_expense([], bad_amount, "shipping")

    def test_duplicate_expenses_are_allowed(self):
        expenses = []
        expense_tracker.add_expense(expenses, "4.50", "coffee", "2023-01-05")
        expense_tracker.add_expense(expenses, "4.50", "coffee", "2023-01-05")
        self.assertEqual(len(expenses), 2)
        summaries = expense_tracker.monthly_summaries(expenses)
        self.assertEqual(summaries[0]["count"], 2)
        self.assertEqual(summaries[0]["total"], Decimal("9.00"))

    def test_duplicate_expenses_keep_their_list_positions(self):
        expenses = []
        expense_tracker.add_expense(expenses, "4.50", "coffee", "2023-01-05")
        expense_tracker.add_expense(expenses, "4.50", "coffee", "2023-01-05")
        expense_tracker.edit_expense(expenses, "2", note="second copy")
        self.assertEqual(expenses[0]["note"], "")
        self.assertEqual(expenses[1]["note"], "second copy")
        removed = expense_tracker.remove_expense(expenses, "1")
        self.assertEqual(removed["note"], "")
        self.assertEqual(len(expenses), 1)
        self.assertEqual(expenses[0]["note"], "second copy")

    def test_filter_expenses_by_category_and_date_range(self):
        self.path.write_text(SAMPLE_CSV, encoding="utf-8")
        expenses = expense_tracker.load_expenses(self.path)

        shipping = expense_tracker.filter_expenses(expenses, category=" Shipping ")
        self.assertEqual(len(shipping), 2)
        self.assertTrue(all(item["category"] == "shipping" for item in shipping))

        january = expense_tracker.filter_expenses(
            expenses, from_date="2023-01-01", to_date="2023-01-31"
        )
        self.assertEqual(len(january), 3)
        combined = expense_tracker.filter_expenses(
            expenses,
            month="2023-01",
            category="packaging",
            from_date="2023-01-15",
        )
        self.assertEqual(len(combined), 1)
        self.assertEqual(combined[0]["amount"], Decimal("12.50"))
        self.assertEqual(
            expense_tracker.filter_expenses(expenses, from_date="2024-01-01"), []
        )

    def test_filter_expenses_rejects_bad_input(self):
        with self.assertRaisesRegex(ValueError, "cannot be after"):
            expense_tracker.filter_expenses(
                [], from_date="2023-02-01", to_date="2023-01-01"
            )
        with self.assertRaises(ValueError):
            expense_tracker.filter_expenses([], category="   ")
        with self.assertRaises(ValueError):
            expense_tracker.filter_expenses([], month="2023-13")
        with self.assertRaises(ValueError):
            expense_tracker.filter_expenses([], to_date="2023-02-30")

    def test_filter_expenses_search_matches_note_and_category(self):
        self.path.write_text(SAMPLE_CSV, encoding="utf-8")
        expenses = expense_tracker.load_expenses(self.path)
        notes = expense_tracker.filter_expenses(expenses, search="  LABEL ")
        self.assertEqual([item["date"] for item in notes], ["2023-01-12"])
        categories = expense_tracker.filter_expenses(expenses, search="pack")
        self.assertEqual(len(categories), 2)
        combined = expense_tracker.filter_expenses(
            expenses, month="2023-01", search="mailers"
        )
        self.assertEqual(len(combined), 1)
        self.assertEqual(combined[0]["amount"], Decimal("12.50"))
        self.assertEqual(
            expense_tracker.filter_expenses(expenses, search="missing"), []
        )
        with self.assertRaisesRegex(ValueError, "search text cannot be empty"):
            expense_tracker.filter_expenses(expenses, search="   ")

    def test_edit_expense_uses_sorted_position(self):
        self.path.write_text(SAMPLE_CSV, encoding="utf-8")
        expenses = expense_tracker.load_expenses(self.path)
        updated = expense_tracker.edit_expense(
            expenses,
            "2",
            amount="12.345",
            category=" Boxes ",
            expense_date="2022-12-30",
            note="",
        )
        self.assertEqual(updated["date"], "2022-12-30")
        self.assertEqual(updated["category"], "boxes")
        self.assertEqual(updated["amount"], Decimal("12.35"))
        self.assertEqual(updated["note"], "")
        self.assertEqual(expenses[1], updated)
        partial = expense_tracker.edit_expense(expenses, "1", note="Updated note")
        self.assertEqual(partial["amount"], Decimal("18.40"))
        self.assertEqual(partial["note"], "Updated note")
        self.assertEqual(len(expenses), 5)

    def test_edit_expense_rejects_bad_input(self):
        self.path.write_text(SAMPLE_CSV, encoding="utf-8")
        expenses = expense_tracker.load_expenses(self.path)
        with self.assertRaisesRegex(ValueError, "at least one field"):
            expense_tracker.edit_expense(expenses, "1")
        with self.assertRaisesRegex(ValueError, "was not found"):
            expense_tracker.edit_expense(expenses, "9", amount="5")
        with self.assertRaisesRegex(ValueError, "greater than 0"):
            expense_tracker.edit_expense(expenses, "1", amount="0")
        with self.assertRaisesRegex(ValueError, "valid date"):
            expense_tracker.edit_expense(expenses, "1", expense_date="2023-02-30")
        self.assertEqual(expenses[0]["amount"], Decimal("18.40"))

    def test_remove_expense_uses_sorted_position(self):
        self.path.write_text(SAMPLE_CSV, encoding="utf-8")
        expenses = expense_tracker.load_expenses(self.path)
        removed = expense_tracker.remove_expense(expenses, "1")
        self.assertEqual(removed["date"], "2022-12-28")
        self.assertEqual(len(expenses), 4)
        removed = expense_tracker.remove_expense(expenses, "4")
        self.assertEqual(removed["date"], "2023-01-20")

    def test_remove_expense_rejects_bad_position(self):
        expenses = []
        expense_tracker.add_expense(expenses, "5", "food", "2023-01-01")
        for bad in ("0", "-1", "abc", "2"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    expense_tracker.remove_expense(expenses, bad)
        self.assertEqual(len(expenses), 1)

    def test_monthly_summaries_split_calendar_months(self):
        self.path.write_text(SAMPLE_CSV, encoding="utf-8")
        expenses = expense_tracker.load_expenses(self.path)
        summaries = expense_tracker.monthly_summaries(expenses)
        self.assertEqual([item["month"] for item in summaries], ["2022-12", "2023-01"])
        self.assertEqual(summaries[0]["count"], 2)
        self.assertEqual(summaries[0]["total"], Decimal("28.25"))
        self.assertEqual(summaries[1]["count"], 3)
        self.assertEqual(summaries[1]["total"], Decimal("76.10"))

    def test_month_category_summary(self):
        self.path.write_text(SAMPLE_CSV, encoding="utf-8")
        expenses = expense_tracker.load_expenses(self.path)
        summary = expense_tracker.month_category_summary(expenses, "2023-01")
        self.assertEqual(summary["count"], 3)
        self.assertEqual(summary["total"], Decimal("76.10"))
        self.assertEqual(
            summary["categories"],
            [
                ("marketplace-fees", Decimal("41.60")),
                ("packaging", Decimal("12.50")),
                ("shipping", Decimal("22.00")),
            ],
        )

    def test_month_without_expenses(self):
        summary = expense_tracker.month_category_summary([], "2023-02")
        self.assertEqual(summary["count"], 0)
        self.assertEqual(summary["total"], Decimal("0.00"))
        self.assertEqual(summary["categories"], [])

    def test_invalid_dates_and_months(self):
        for bad_date in ("2023-02-30", "2023-1-5", "01/05/2023"):
            with self.subTest(bad_date=bad_date):
                with self.assertRaises(ValueError):
                    expense_tracker.add_expense([], "5", "food", bad_date)
        for bad_month in ("2023-13", "2023-1", "202301", "abcd-ef"):
            with self.subTest(bad_month=bad_month):
                with self.assertRaises(ValueError):
                    expense_tracker.validate_month(bad_month)

    def test_malformed_row_reports_row_number(self):
        self.path.write_text(
            "date,category,amount,note\n2023-01-01,food,-4,oops\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "row 2"):
            expense_tracker.load_expenses(self.path)

    def test_wrong_header_is_rejected(self):
        self.path.write_text("date,amount\n2023-01-01,4\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unexpected CSV header"):
            expense_tracker.load_expenses(self.path)


def run_cli(argv):
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = expense_tracker.main(argv)
    return code, out.getvalue(), err.getvalue()


class ExpenseCliTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.path = str(Path(self.tempdir.name) / "expenses.csv")

    def test_add_then_summarize(self):
        code, out, _ = run_cli(
            [
                "add", "--file", self.path, "18.40", "Shipping",
                "--date", "2022-12-28", "--note", "Outbound pair",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("Added $18.40 for shipping on 2022-12-28", out)
        run_cli(
            [
                "add", "--file", self.path, "22.00", "shipping",
                "--date", "2023-01-12",
            ]
        )

        code, out, _ = run_cli(["summary", "--file", self.path])
        self.assertEqual(code, 0)
        self.assertIn("2022-12: 1 expense, $18.40", out)
        self.assertIn("2023-01: 1 expense, $22.00", out)
        self.assertIn("Total: 2 expenses, $40.40", out)

        code, out, _ = run_cli(
            ["summary", "--file", self.path, "--month", "2023-01"]
        )
        self.assertEqual(code, 0)
        self.assertIn("shipping:  $22.00 (1 expense)", out)
        self.assertIn("Total:     $22.00 (1 expense)", out)

    def test_invalid_month_returns_error(self):
        code, _, err = run_cli(
            ["summary", "--file", self.path, "--month", "2023-13"]
        )
        self.assertEqual(code, 1)
        self.assertIn("month must use YYYY-MM format", err)

    def test_list_search_filter(self):
        Path(self.path).write_text(SAMPLE_CSV, encoding="utf-8")
        code, out, err = run_cli(
            ["list", "--file", self.path, "--search", "return"]
        )
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("2023-01-12 | shipping | $22.00 | Return label", out)
        self.assertNotIn("2023-01-20", out)

        code, out, _ = run_cli(
            ["list", "--file", self.path, "--search", "packaging"]
        )
        self.assertEqual(code, 0)
        self.assertIn("2022-12-31", out)
        self.assertIn("2023-01-20", out)

        code, _, err = run_cli(
            ["list", "--file", self.path, "--search", "  "]
        )
        self.assertEqual(code, 1)
        self.assertIn("search text cannot be empty", err)

    def test_edit_command_updates_and_clears_note(self):
        Path(self.path).write_text(SAMPLE_CSV, encoding="utf-8")
        code, out, err = run_cli(
            [
                "edit", "--file", self.path, "4",
                "--amount", "24.50", "--category", "Shipping",
                "--date", "2023-01-13", "--note", "",
            ]
        )
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(out.strip(), "Updated 2023-01-13 | shipping | $24.50")
        saved = expense_tracker.load_expenses(self.path)
        self.assertEqual(saved[3]["amount"], Decimal("24.50"))
        self.assertEqual(saved[3]["note"], "")

        code, out, _ = run_cli(
            ["edit", "--file", self.path, "2", "--note", "New box supplier"]
        )
        self.assertEqual(code, 0)
        self.assertIn("$9.85 | New box supplier", out)

        code, _, err = run_cli(["edit", "--file", self.path, "9", "--note", "x"])
        self.assertEqual(code, 1)
        self.assertIn("was not found", err)

        code, _, err = run_cli(["edit", "--file", self.path, "1"])
        self.assertEqual(code, 1)
        self.assertIn("at least one field", err)

    def test_list_filters_month(self):
        Path(self.path).write_text(SAMPLE_CSV, encoding="utf-8")
        code, out, _ = run_cli(["list", "--file", self.path, "--month", "2022-12"])
        self.assertEqual(code, 0)
        self.assertIn("1. 2022-12-28 | shipping | $18.40", out)
        self.assertNotIn("2023-01-03", out)

    def test_list_numbers_and_remove_command(self):
        Path(self.path).write_text(SAMPLE_CSV, encoding="utf-8")
        code, out, _ = run_cli(["list", "--file", self.path])
        self.assertEqual(code, 0)
        self.assertIn("1. 2022-12-28 | shipping | $18.40", out)
        self.assertIn("5. 2023-01-20 | packaging | $12.50", out)

        code, out, _ = run_cli(["remove", "--file", self.path, "2"])
        self.assertEqual(code, 0)
        self.assertIn("Removed 2022-12-31 | packaging | $9.85", out)
        remaining = expense_tracker.load_expenses(self.path)
        self.assertEqual(len(remaining), 4)
        self.assertNotIn("2022-12-31", [item["date"] for item in remaining])

        code, _, err = run_cli(["remove", "--file", self.path, "9"])
        self.assertEqual(code, 1)
        self.assertIn("was not found", err)

    def test_monthly_budget_comparison(self):
        Path(self.path).write_text(SAMPLE_CSV, encoding="utf-8")
        code, out, _ = run_cli(
            [
                "summary", "--file", self.path,
                "--month", "2023-01", "--budget", "100",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("Total:             $76.10 (3 expenses)", out)
        self.assertIn("Budget: $100.00 (remaining $23.90)", out)

        code, out, _ = run_cli(
            [
                "summary", "--file", self.path,
                "--month", "2023-01", "--budget", "50",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("Budget: $50.00 (over by $26.10)", out)

        code, out, _ = run_cli(
            [
                "summary", "--file", self.path,
                "--month", "2023-05", "--budget", "40",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("Budget: $40.00 (remaining $40.00)", out)

    def test_budget_requires_month_and_positive_amount(self):
        Path(self.path).write_text(SAMPLE_CSV, encoding="utf-8")
        code, _, err = run_cli(
            ["summary", "--file", self.path, "--budget", "100"]
        )
        self.assertEqual(code, 1)
        self.assertIn("--budget requires --month", err)

        code, _, err = run_cli(
            [
                "summary", "--file", self.path,
                "--month", "2023-01", "--budget", "0",
            ]
        )
        self.assertEqual(code, 1)
        self.assertIn("greater than 0", err)

    def test_list_filters_category_and_dates(self):
        Path(self.path).write_text(SAMPLE_CSV, encoding="utf-8")
        code, out, _ = run_cli(
            [
                "list", "--file", self.path,
                "--category", "Shipping",
                "--from", "2023-01-01", "--to", "2023-01-31",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("2023-01-12 | shipping | $22.00", out)
        self.assertNotIn("2022-12-28", out)
        self.assertNotIn("packaging", out)

        code, _, err = run_cli(
            [
                "list", "--file", self.path,
                "--from", "2023-02-01", "--to", "2023-01-01",
            ]
        )
        self.assertEqual(code, 1)
        self.assertIn("from date cannot be after to date", err)


if __name__ == "__main__":
    unittest.main()
