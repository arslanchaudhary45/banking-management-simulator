# Banking Management Simulator

Simulate accounts, deposits, withdrawals, transfers and transaction histories. Open savings and current accounts, move money between them and inspect every transaction. All money is stored and computed as integer cents with `decimal.Decimal` — never floats — so balances are always exact.

## Web app

```bash
cd banking-management-simulator
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser. The web app covers everything the CLI does: open accounts, deposit, withdraw, transfer and view each account's full transaction history. Set the `PORT` environment variable to run on a different port.

## Setup

```bash
cd banking-management-simulator
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Requirements

- Python 3.12+
- Flask (for the web app only; see `requirements.txt`)

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests in `tests/` cover the service layer in `banking.py`: account opening, deposits, withdrawals, transfers (including insufficient-funds and same-account cases), money parsing with Decimal, histories and corrupted data files.

## Architecture

- `banking.py` — the service layer: rules, validation and storage (typed functions, `BankError` on bad input). The `cmd_*` functions at the bottom are thin command-line wrappers around it.
- `app.py` — the Flask web UI: thin routes that validate HTTP input and call the service. No domain rules live in the routes.
- `templates/` + `static/` — the web pages and the shared design system (same layout, colors and components as the other projects).
- `banking.json` — the data file (created on first use; shipped with a small amount of clearly-marked demo data).

## Command line

```bash
cd banking-management-simulator
python3 banking.py --help
```

## Commands

```bash
python3 banking.py create "Ayesha Khan" --type savings --opening 10000.00
```

```bash
python3 banking.py create "Bilal Ahmed" --type current --opening 5000
```

```bash
python3 banking.py deposit 1 2500.50 --note "Salary"
```

```bash
python3 banking.py withdraw 1 1000 --note "ATM"
```

```bash
python3 banking.py transfer 1 2 1500.25 --note "Rent share"
```

```bash
python3 banking.py balance 1
```

```bash
python3 banking.py history 1
```

```bash
python3 banking.py list
```

## Data

Accounts and transactions are saved in `banking.json` in this folder. Balances and transaction amounts are integer cents. Each transaction records its type (`deposit`, `withdrawal`, `transfer-in`, `transfer-out` or `account-opening`), the amount in cents and the balance after the transaction.
