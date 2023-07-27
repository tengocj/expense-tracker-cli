# Expense Tracker CLI

A small Python command-line expense log. Expenses are stored locally in a CSV
file with a date, category, amount and optional note. Summaries are grouped by
calendar month, with an optional per-category breakdown for one month.

## Prerequisites

- Python 3.8 or newer (standard library only)

## Usage

Data is stored in `expenses.csv` unless `--file` is given. Categories are
trimmed and lowercased so `Shipping` and `shipping` are counted together.

```bash
# Add expenses
python3 expense_tracker.py add 18.40 shipping --date 2022-12-28 --note "Outbound pair"
python3 expense_tracker.py add 22.00 shipping --date 2023-01-12
python3 expense_tracker.py add 12.50 packaging --date 2023-01-20

# Review them
python3 expense_tracker.py list
python3 expense_tracker.py list --month 2023-01
python3 expense_tracker.py summary
python3 expense_tracker.py summary --month 2023-01
```

Amounts must be greater than zero and are rounded half-up to cents. Without
`--date`, today's local date is used.

### Sample output

Using the synthetic file in `examples/sample_expenses.csv`:

```text
$ python3 expense_tracker.py summary --file examples/sample_expenses.csv
Monthly summary
---------------
2022-12: 2 expenses, $28.25
2023-01: 3 expenses, $76.10
Total: 5 expenses, $104.35

$ python3 expense_tracker.py summary --file examples/sample_expenses.csv --month 2023-01
Summary for 2023-01
-------------------
marketplace-fees:  $41.60 (1 expense)
packaging:         $12.50 (1 expense)
shipping:          $22.00 (1 expense)
Total:             $76.10 (3 expenses)
```

## Data format

`expenses.csv` has the header `date,category,amount,note`. Each row is one
expense; identical rows are allowed because two equal purchases on the same day
are plausible. A missing file is treated as empty and created on the first add.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Limitations

- Single currency; no currency symbols or conversion.
- No budgets, recurring expenses, editing or deleting individual rows.
- Months are calendar months based on the date string; time zones are ignored.
- CSV files with a different header or malformed rows are rejected with an error
  instead of being partially imported.
