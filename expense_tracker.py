#!/usr/bin/env python3
"""Track expenses in a CSV file and summarize them by calendar month."""

import argparse
import csv
import os
import re
import sys
import tempfile
from datetime import date as date_cls, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

CENTS = Decimal("0.01")
FIELDNAMES = ["date", "category", "amount", "note"]
MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
DEFAULT_FILE = "expenses.csv"


def round_money(value):
    return Decimal(value).quantize(CENTS, rounding=ROUND_HALF_UP)


def parse_money(value):
    """Parse a positive expense amount and round it to cents."""
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("amount must be a valid number")
    if not amount.is_finite():
        raise ValueError("amount must be a valid number")
    if amount <= 0:
        raise ValueError("amount must be greater than 0")
    return round_money(amount)


def validate_date(value):
    """Validate a YYYY-MM-DD date and return it normalized."""
    text = str(value).strip()
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("date must be a valid date in YYYY-MM-DD format")
    if parsed.isoformat() != text:
        raise ValueError("date must be a valid date in YYYY-MM-DD format")
    return text


def validate_month(value):
    """Validate a YYYY-MM month string."""
    text = str(value).strip()
    if not MONTH_PATTERN.match(text):
        raise ValueError("month must use YYYY-MM format")
    return text


def normalize_category(value):
    category = " ".join(str(value).strip().lower().split())
    if not category:
        raise ValueError("category cannot be empty")
    return category


def format_money(amount):
    amount = round_money(amount)
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):.2f}"


def load_expenses(path):
    """Load expenses from CSV. A missing file is treated as empty."""
    path = Path(path)
    if not path.exists():
        return []

    expenses = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            return []
        if reader.fieldnames != FIELDNAMES:
            raise ValueError(
                "unexpected CSV header; expected: " + ",".join(FIELDNAMES)
            )
        for row_number, row in enumerate(reader, start=2):
            if all(value is None or value.strip() == "" for value in row.values()):
                continue
            try:
                expenses.append(
                    {
                        "date": validate_date(row.get("date")),
                        "category": normalize_category(row.get("category")),
                        "amount": parse_money(row.get("amount")),
                        "note": (row.get("note") or "").strip(),
                    }
                )
            except ValueError as error:
                raise ValueError(f"row {row_number}: {error}")
    return expenses


def save_expenses(path, expenses):
    """Write expenses atomically."""
    path = Path(path)
    if path.parent != Path("."):
        path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        newline="",
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    )
    temp_path = Path(handle.name)
    try:
        with handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
            writer.writeheader()
            for expense in expenses:
                writer.writerow(
                    {
                        "date": expense["date"],
                        "category": expense["category"],
                        "amount": f"{round_money(expense['amount']):.2f}",
                        "note": expense["note"],
                    }
                )
        os.replace(str(temp_path), str(path))
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def add_expense(expenses, amount, category, expense_date=None, note=""):
    """Add an expense and return it. The date defaults to today."""
    clean_date = (
        date_cls.today().isoformat()
        if expense_date is None
        else validate_date(expense_date)
    )
    expense = {
        "date": clean_date,
        "category": normalize_category(category),
        "amount": parse_money(amount),
        "note": str(note).strip(),
    }
    expenses.append(expense)
    return expense


def filter_expenses(
    expenses, month=None, category=None, from_date=None, to_date=None, search=None
):
    """Return expenses matching every supplied list filter."""
    if month is not None:
        month = validate_month(month)
    clean_category = None
    if category is not None:
        clean_category = normalize_category(category)
    start = validate_date(from_date) if from_date is not None else None
    end = validate_date(to_date) if to_date is not None else None
    if start is not None and end is not None and start > end:
        raise ValueError("from date cannot be after to date")
    needle = None
    if search is not None:
        needle = str(search).strip().lower()
        if not needle:
            raise ValueError("search text cannot be empty")

    filtered = []
    for expense in expenses:
        if month is not None and expense["date"][:7] != month:
            continue
        if clean_category is not None and expense["category"] != clean_category:
            continue
        if start is not None and expense["date"] < start:
            continue
        if end is not None and expense["date"] > end:
            continue
        if needle is not None:
            if (
                needle not in expense["category"]
                and needle not in expense["note"].lower()
            ):
                continue
        filtered.append(expense)
    return filtered


def sorted_expenses(expenses):
    """Return expenses ordered by date, keeping file order for ties."""
    return sorted(expenses, key=lambda item: item["date"])


def expense_position(expenses, number):
    """Return the 0-based index of a sorted 1-based expense number."""
    try:
        position = int(str(number).strip())
    except ValueError:
        raise ValueError("expense number must be an integer")
    if position <= 0:
        raise ValueError("expense number must be a positive integer")
    ordered = sorted_expenses(expenses)
    if position > len(ordered):
        raise ValueError(f"expense #{position} was not found")
    return expenses.index(ordered[position - 1])


def edit_expense(
    expenses, number, amount=None, category=None, expense_date=None, note=None
):
    """Update fields on the expense at the 1-based position shown by list."""
    if all(value is None for value in (amount, category, expense_date, note)):
        raise ValueError("nothing to update; provide at least one field")
    index = expense_position(expenses, number)
    updated = dict(expenses[index])
    if amount is not None:
        updated["amount"] = parse_money(amount)
    if category is not None:
        updated["category"] = normalize_category(category)
    if expense_date is not None:
        updated["date"] = validate_date(expense_date)
    if note is not None:
        updated["note"] = str(note).strip()
    expenses[index] = updated
    return updated


def remove_expense(expenses, number):
    """Remove the expense at the 1-based position shown by list."""
    index = expense_position(expenses, number)
    removed = expenses.pop(index)
    return removed


def monthly_summaries(expenses):
    """Group expenses by calendar month, sorted by month."""
    grouped = {}
    for expense in expenses:
        month = expense["date"][:7]
        bucket = grouped.setdefault(
            month,
            {"month": month, "count": 0, "total": Decimal("0"), "categories": {}},
        )
        bucket["count"] += 1
        bucket["total"] += expense["amount"]
        bucket["categories"][expense["category"]] = (
            bucket["categories"].get(expense["category"], Decimal("0"))
            + expense["amount"]
        )

    summaries = []
    for month in sorted(grouped):
        bucket = grouped[month]
        bucket["total"] = round_money(bucket["total"])
        summaries.append(bucket)
    return summaries


def month_category_summary(expenses, month):
    """Return category totals and count for one YYYY-MM month."""
    month = validate_month(month)
    totals = {}
    count = 0
    total = Decimal("0")
    for expense in expenses:
        if expense["date"][:7] != month:
            continue
        count += 1
        total += expense["amount"]
        totals[expense["category"]] = (
            totals.get(expense["category"], Decimal("0")) + expense["amount"]
        )
    return {
        "month": month,
        "count": count,
        "total": round_money(total),
        "categories": [
            (category, round_money(totals[category]))
            for category in sorted(totals)
        ],
    }


def plural_expenses(count):
    return "expense" if count == 1 else "expenses"


def add_file_argument(parser):
    parser.add_argument(
        "--file",
        default=DEFAULT_FILE,
        help=f"CSV file to use (default: {DEFAULT_FILE})",
    )


def build_parser():
    parser = argparse.ArgumentParser(
        description="Record expenses locally and summarize them by month."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    add_parser = subparsers.add_parser("add", help="add an expense")
    add_file_argument(add_parser)
    add_parser.add_argument("amount", help="positive amount, e.g. 18.40")
    add_parser.add_argument("category", help="expense category, e.g. shipping")
    add_parser.add_argument(
        "--date", help="expense date as YYYY-MM-DD (default: today)"
    )
    add_parser.add_argument("--note", default="", help="optional note")

    list_parser = subparsers.add_parser("list", help="list expenses")
    add_file_argument(list_parser)
    list_parser.add_argument("--month", help="only show one YYYY-MM month")
    list_parser.add_argument("--category", help="only show one category")
    list_parser.add_argument(
        "--from", dest="from_date", help="only show expenses on or after YYYY-MM-DD"
    )
    list_parser.add_argument(
        "--to", dest="to_date", help="only show expenses on or before YYYY-MM-DD"
    )
    list_parser.add_argument(
        "--search", help="only show expenses matching this note or category text"
    )

    edit_parser = subparsers.add_parser(
        "edit", help="edit an expense using the number shown by list"
    )
    add_file_argument(edit_parser)
    edit_parser.add_argument("number", help="expense number from list")
    edit_parser.add_argument("--amount", help="new positive amount")
    edit_parser.add_argument("--category", help="new category")
    edit_parser.add_argument("--date", help="new date as YYYY-MM-DD")
    edit_parser.add_argument("--note", help="new note; use empty text to clear")

    remove_parser = subparsers.add_parser(
        "remove", help="remove an expense using the number shown by list"
    )
    add_file_argument(remove_parser)
    remove_parser.add_argument("number", help="expense number from list")

    summary_parser = subparsers.add_parser(
        "summary", help="show monthly totals or one month by category"
    )
    add_file_argument(summary_parser)
    summary_parser.add_argument(
        "--month", help="show category totals for one YYYY-MM month"
    )
    summary_parser.add_argument(
        "--budget", help="compare one month's total with a budget amount"
    )

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        expenses = load_expenses(args.file)
        if args.command == "add":
            expense = add_expense(
                expenses, args.amount, args.category, args.date, args.note
            )
            save_expenses(args.file, expenses)
            print(
                f"Added {format_money(expense['amount'])} for "
                f"{expense['category']} on {expense['date']}"
            )
        elif args.command == "list":
            expenses = filter_expenses(
                expenses,
                month=args.month,
                category=args.category,
                from_date=args.from_date,
                to_date=args.to_date,
                search=args.search,
            )
            if not expenses:
                print("No expenses found.")
            else:
                for number, expense in enumerate(
                    sorted_expenses(expenses), start=1
                ):
                    line = (
                        f"{number}. {expense['date']} | "
                        f"{expense['category']} | "
                        f"{format_money(expense['amount'])}"
                    )
                    if expense["note"]:
                        line += f" | {expense['note']}"
                    print(line)
        elif args.command == "edit":
            expense = edit_expense(
                expenses,
                args.number,
                amount=args.amount,
                category=args.category,
                expense_date=args.date,
                note=args.note,
            )
            save_expenses(args.file, expenses)
            line = (
                f"Updated {expense['date']} | {expense['category']} | "
                f"{format_money(expense['amount'])}"
            )
            if expense["note"]:
                line += f" | {expense['note']}"
            print(line)
        elif args.command == "remove":
            expense = remove_expense(expenses, args.number)
            save_expenses(args.file, expenses)
            print(
                f"Removed {expense['date']} | {expense['category']} | "
                f"{format_money(expense['amount'])}"
            )
        elif args.command == "summary":
            if args.budget is not None and args.month is None:
                raise ValueError("--budget requires --month")
            budget = (
                parse_money(args.budget) if args.budget is not None else None
            )
            if args.month is not None:
                summary = month_category_summary(expenses, args.month)
                if summary["count"] == 0:
                    print(f"No expenses found for {summary['month']}.")
                    if budget is not None:
                        print(
                            f"Budget: {format_money(budget)} "
                            f"(remaining {format_money(budget)})"
                        )
                    return 0
                print(f"Summary for {summary['month']}")
                print("-" * len(f"Summary for {summary['month']}"))
                width = max(len(category) for category, _ in summary["categories"]) + 2
                for category, amount in summary["categories"]:
                    count = sum(
                        1
                        for expense in expenses
                        if expense["date"][:7] == summary["month"]
                        and expense["category"] == category
                    )
                    print(
                        f"{category + ':':<{width}} {format_money(amount)} "
                        f"({count} {plural_expenses(count)})"
                    )
                print(
                    f"{'Total:':<{width}} {format_money(summary['total'])} "
                    f"({summary['count']} {plural_expenses(summary['count'])})"
                )
                if budget is not None:
                    remaining = round_money(budget - summary["total"])
                    if remaining >= 0:
                        print(
                            f"Budget: {format_money(budget)} "
                            f"(remaining {format_money(remaining)})"
                        )
                    else:
                        print(
                            f"Budget: {format_money(budget)} "
                            f"(over by {format_money(-remaining)})"
                        )
            else:
                summaries = monthly_summaries(expenses)
                if not summaries:
                    print("No expenses recorded.")
                    return 0
                print("Monthly summary")
                print("---------------")
                grand_total = Decimal("0")
                grand_count = 0
                for summary in summaries:
                    grand_total += summary["total"]
                    grand_count += summary["count"]
                    print(
                        f"{summary['month']}: {summary['count']} "
                        f"{plural_expenses(summary['count'])}, "
                        f"{format_money(summary['total'])}"
                    )
                print(
                    f"Total: {grand_count} {plural_expenses(grand_count)}, "
                    f"{format_money(grand_total)}"
                )
    except (ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
