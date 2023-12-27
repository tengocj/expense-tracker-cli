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
python3 expense_tracker.py list --category shipping --from 2023-01-01 --to 2023-01-31
python3 expense_tracker.py list --search return
python3 expense_tracker.py summary
python3 expense_tracker.py summary --month 2023-01
python3 expense_tracker.py summary --month 2023-01 --budget 100

# Edit or remove the expense shown as number 2 by list
python3 expense_tracker.py edit 2 --amount 24.50 --note "Updated box supplier"
python3 expense_tracker.py edit 2 --note ""
python3 expense_tracker.py remove 2
```

Amounts must be greater than zero and are rounded half-up to cents. Without
`--date`, today's local date is used. `list` filters can be combined, and all
supplied filters must match. `--search` checks categories and notes, ignoring
letter case. Numbered list output is ordered by date; `edit` and `remove` use
that same order, so run `list` first when you are unsure of the number. `edit`
accepts `--amount`, `--category`, `--date` and `--note`, and keeps fields you
leave out unchanged. Passing `--note ""` clears the note.

With `--month`, `summary` accepts `--budget` to show how much is left or how far
the month went over. The budget is only given on the command line and is not
stored in the CSV.

### Sample output

Using the synthetic file in `examples/sample_expenses.csv`:

```text
$ python3 expense_tracker.py list --file examples/sample_expenses.csv
1. 2022-12-28 | shipping | $18.40 | Outbound pair
2. 2022-12-31 | packaging | $9.85 | Boxes and tape
3. 2023-01-03 | marketplace-fees | $41.60 | Marketplace fee
4. 2023-01-12 | shipping | $22.00 | Return label
5. 2023-01-20 | packaging | $12.50 | Bubble mailers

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

$ python3 expense_tracker.py summary --file examples/sample_expenses.csv --month 2023-01 --budget 100
Summary for 2023-01
-------------------
marketplace-fees:  $41.60 (1 expense)
packaging:         $12.50 (1 expense)
shipping:          $22.00 (1 expense)
Total:             $76.10 (3 expenses)
Budget: $100.00 (remaining $23.90)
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
- Budgets are only checked for one month at a time and are not saved.
- No recurring expenses or bulk editing; expenses are edited or removed one
  numbered row at a time.
- `--search` only checks the category and note text, not the amount or date.
- Months are calendar months based on the date string; time zones are ignored.
- CSV files with a different header or malformed rows are rejected with an error
  instead of being partially imported.
