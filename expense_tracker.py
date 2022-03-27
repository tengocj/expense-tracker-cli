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


