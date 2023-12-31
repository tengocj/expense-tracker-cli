# Expense Tracker CLI

Tiny expense log in a CSV file, with monthly totals and an optional budget
check. Python 3 standard library only.

```bash
python3 expense_tracker.py add 18.40 shipping --date 2022-12-28 --note "Outbound pair"
python3 expense_tracker.py add 22.00 shipping --date 2023-01-12 --note "Return label"
python3 expense_tracker.py list
python3 expense_tracker.py summary --month 2023-01 --budget 100
```

Data goes in `expenses.csv` unless you pass `--file`. Amounts are positive and
rounded to cents; categories are trimmed and lowercased. If you leave off
`--date`, it uses today.

`list` can filter by `--month`, `--category`, `--from`, `--to` or `--search`.
The numbers in the list are sorted by date and are what `edit` and `remove`
expect. `edit` only changes the flags you pass, so `--note ""` clears a note.

Try the sample file:

```bash
python3 expense_tracker.py list --file examples/sample_expenses.csv
python3 expense_tracker.py summary --file examples/sample_expenses.csv
```

Tests: `python3 -m unittest discover`.
