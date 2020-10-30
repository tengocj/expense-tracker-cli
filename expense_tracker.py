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


