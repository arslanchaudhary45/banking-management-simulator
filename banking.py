#!/usr/bin/env python3
"""Banking Management Simulator — accounts, deposits, withdrawals,
transfers and transaction histories.

Architecture
------------
This module is the **service layer**: pure functions that own the data
and the rules (``load_data`` / ``save_data`` plus ``create_account``,
``deposit``, ``withdraw``, ``transfer`` and ``account_history``). They
raise :class:`BankError` on bad input or a missing account instead of
printing or exiting, so the command-line app and the Flask web app
(``app.py``) can both use them.

The ``cmd_*`` functions at the bottom are the thin command-line
wrappers: they turn parsed arguments into service calls and print the
results. ``app.py`` does the same for HTTP requests.

Money is stored and computed as **integer cents** (never floats):
:func:`parse_money` converts user input like ``"1500.50"`` to cents
with :class:`decimal.Decimal`, and :func:`format_money` renders cents
back. A transfer moves cents between two accounts and records both
sides, so the books always balance.

Data is stored in ``banking.json`` next to this file.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from decimal import Decimal, InvalidOperation

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "banking.json")

ACCOUNT_TYPES = ("savings", "current")
TRANSACTION_TYPES = ("deposit", "withdrawal", "transfer-in",
                     "transfer-out", "account-opening")


class BankError(ValueError):
    """Raised when a banking operation is invalid (bad input, missing account)."""


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def empty_store() -> dict:
    """Return a fresh, empty data store."""
    return {"accounts": [], "transactions": []}


def load_data() -> dict:
    """Load the store from :data:`DATA_FILE`.

    Returns an empty store when the file does not exist yet, and also
    when it is corrupted (a warning is printed to stderr in that case).
    """
    if not os.path.exists(DATA_FILE):
        return empty_store()
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError:
            print(f"Warning: {DATA_FILE} is corrupted; starting with an "
                  "empty store.", file=sys.stderr)
            return empty_store()
    if not isinstance(data, dict):
        return empty_store()
    store = empty_store()
    store.update({k: v for k, v in data.items() if k in store
                  and isinstance(v, list)})
    return store


def save_data(data: dict) -> None:
    """Persist ``data`` to :data:`DATA_FILE` as indented JSON."""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Pure helpers (no I/O) — money is integer cents, never floats
# ---------------------------------------------------------------------------

def parse_money(value: str) -> int:
    """Parse a money amount like ``"1500.50"`` into integer cents.

    Uses :class:`decimal.Decimal`, never floats, so money math is exact.
    Raises :class:`BankError` on bad input, negative amounts, or more
    than two decimal places.
    """
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise BankError(f"invalid amount {value!r}: expected a number "
                        "like 1500.50")
    if amount < 0:
        raise BankError("Amount cannot be negative.")
    if -amount.as_tuple().exponent > 2:
        raise BankError(f"invalid amount {value!r}: at most two decimal "
                        "places allowed")
    return int(amount * 100)


def format_money(cents: int) -> str:
    """Format integer ``cents`` as e.g. ``"Rs 1,500.50"``."""
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}Rs {cents // 100:,}.{cents % 100:02d}"


def next_id(items: list[dict]) -> int:
    """Return the next free id for a list of records."""
    return max((r["id"] for r in items), default=0) + 1


def find_account(data: dict, account_id: int) -> dict | None:
    """Return the account with ``account_id``, or ``None`` when missing."""
    for account in data["accounts"]:
        if account["id"] == account_id:
            return account
    return None


def _record(data: dict, account_id: int, kind: str, amount_cents: int,
            balance_after_cents: int, note: str = "") -> dict:
    """Append a transaction record and return it (no save; caller saves)."""
    txn = {
        "id": next_id(data["transactions"]),
        "account_id": account_id,
        "type": kind,
        "amount_cents": amount_cents,
        "balance_after_cents": balance_after_cents,
        "note": note,
        "date": date.today().isoformat(),
    }
    data["transactions"].append(txn)
    return txn


# ---------------------------------------------------------------------------
# Service operations
# ---------------------------------------------------------------------------

def create_account(holder: str, account_type: str = "savings",
                   initial_cents: int = 0) -> dict:
    """Open an account, persist it and return it.

    Raises :class:`BankError` when the holder name is blank, the type
    is unknown, or the opening balance is negative. An opening balance
    above zero is recorded as an ``account-opening`` transaction.
    """
    holder = holder.strip()
    if not holder:
        raise BankError("Account holder name is required.")
    if account_type not in ACCOUNT_TYPES:
        raise BankError(f"Invalid account type {account_type!r}: expected "
                        f"one of {', '.join(ACCOUNT_TYPES)}.")
    if not isinstance(initial_cents, int) or initial_cents < 0:
        raise BankError("Opening balance cannot be negative.")
    data = load_data()
    account = {
        "id": next_id(data["accounts"]),
        "holder": holder,
        "type": account_type,
        "balance_cents": initial_cents,
        "created": date.today().isoformat(),
    }
    data["accounts"].append(account)
    if initial_cents > 0:
        _record(data, account["id"], "account-opening", initial_cents,
                initial_cents, "Opening balance")
    save_data(data)
    return account


def _get_account(data: dict, account_id: int) -> dict:
    """Return the account or raise :class:`BankError`."""
    account = find_account(data, account_id)
    if account is None:
        raise BankError(f"No account with id {account_id}.")
    return account


def _require_positive(cents: int) -> None:
    """Raise :class:`BankError` unless ``cents`` is a positive amount."""
    if not isinstance(cents, int) or isinstance(cents, bool) or cents <= 0:
        raise BankError("Amount must be greater than zero.")


def deposit(account_id: int, amount_cents: int,
            note: str = "") -> dict:
    """Deposit ``amount_cents`` into an account and return the transaction.

    Raises :class:`BankError` on a missing account or a non-positive amount.
    """
    _require_positive(amount_cents)
    data = load_data()
    account = _get_account(data, account_id)
    account["balance_cents"] += amount_cents
    txn = _record(data, account_id, "deposit", amount_cents,
                  account["balance_cents"], note.strip())
    save_data(data)
    return txn


def withdraw(account_id: int, amount_cents: int,
             note: str = "") -> dict:
    """Withdraw ``amount_cents`` from an account and return the transaction.

    Raises :class:`BankError` on a missing account, a non-positive
    amount, or insufficient funds (no overdraft is allowed).
    """
    _require_positive(amount_cents)
    data = load_data()
    account = _get_account(data, account_id)
    if amount_cents > account["balance_cents"]:
        raise BankError(
            f"Insufficient funds: balance is "
            f"{format_money(account['balance_cents'])}, tried to withdraw "
            f"{format_money(amount_cents)}.")
    account["balance_cents"] -= amount_cents
    txn = _record(data, account_id, "withdrawal", amount_cents,
                  account["balance_cents"], note.strip())
    save_data(data)
    return txn


def transfer(from_id: int, to_id: int, amount_cents: int,
             note: str = "") -> tuple[dict, dict]:
    """Move ``amount_cents`` from one account to another.

    Returns ``(out_transaction, in_transaction)``. The move is atomic
    in the sense that every check (both accounts exist, accounts
    differ, amount positive, funds available) runs before either
    balance changes. Raises :class:`BankError` on any failed check.
    """
    _require_positive(amount_cents)
    if from_id == to_id:
        raise BankError("Cannot transfer to the same account.")
    data = load_data()
    source = _get_account(data, from_id)
    target = _get_account(data, to_id)
    if amount_cents > source["balance_cents"]:
        raise BankError(
            f"Insufficient funds: balance is "
            f"{format_money(source['balance_cents'])}, tried to transfer "
            f"{format_money(amount_cents)}.")
    source["balance_cents"] -= amount_cents
    target["balance_cents"] += amount_cents
    out_txn = _record(data, from_id, "transfer-out", amount_cents,
                      source["balance_cents"], note.strip())
    in_txn = _record(data, to_id, "transfer-in", amount_cents,
                     target["balance_cents"], note.strip())
    save_data(data)
    return out_txn, in_txn


def balance(account_id: int) -> int:
    """Return an account's balance in integer cents."""
    return _get_account(load_data(), account_id)["balance_cents"]


def list_accounts() -> list[dict]:
    """Return all accounts, each with a formatted ``balance`` string."""
    return [{**a, "balance": format_money(a["balance_cents"])}
            for a in load_data()["accounts"]]


def account_history(account_id: int) -> list[dict]:
    """Return one account's transactions, newest first, each with a
    formatted ``amount`` and ``balance_after`` string.

    Raises :class:`BankError` when the account does not exist.
    """
    data = load_data()
    _get_account(data, account_id)
    rows = [t for t in data["transactions"]
            if t["account_id"] == account_id]
    rows.sort(key=lambda t: t["id"], reverse=True)
    return [{**t,
             "amount": format_money(t["amount_cents"]),
             "balance_after": format_money(t["balance_after_cents"])}
            for t in rows]


def stats() -> dict:
    """Return dashboard figures: account/transaction counts and the
    total balance across all accounts (integer cents and formatted)."""
    data = load_data()
    total = sum(a["balance_cents"] for a in data["accounts"])
    return {
        "accounts": len(data["accounts"]),
        "transactions": len(data["transactions"]),
        "total_balance_cents": total,
        "total_balance": format_money(total),
    }


# ---------------------------------------------------------------------------
# Command-line wrappers (thin: arguments -> service -> printed output)
# ---------------------------------------------------------------------------

def _err(exc: BankError) -> int:
    """Print a service error to stderr and return exit code 1."""
    print(f"Error: {exc}", file=sys.stderr)
    return 1


def cmd_create(args: argparse.Namespace) -> int:
    """Open an account from parsed CLI arguments."""
    try:
        account = create_account(args.holder, args.type,
                                 parse_money(args.opening))
    except BankError as exc:
        return _err(exc)
    print(f"Opened {account['type']} account [{account['id']}] for "
          f"{account['holder']} with balance "
          f"{format_money(account['balance_cents'])}.")
    return 0


def cmd_deposit(args: argparse.Namespace) -> int:
    """Deposit from parsed CLI arguments."""
    try:
        txn = deposit(args.id, parse_money(args.amount), args.note)
    except BankError as exc:
        return _err(exc)
    print(f"Deposited {format_money(txn['amount_cents'])} into account "
          f"[{args.id}]; new balance "
          f"{format_money(txn['balance_after_cents'])}.")
    return 0


def cmd_withdraw(args: argparse.Namespace) -> int:
    """Withdraw from parsed CLI arguments."""
    try:
        txn = withdraw(args.id, parse_money(args.amount), args.note)
    except BankError as exc:
        return _err(exc)
    print(f"Withdrew {format_money(txn['amount_cents'])} from account "
          f"[{args.id}]; new balance "
          f"{format_money(txn['balance_after_cents'])}.")
    return 0


def cmd_transfer(args: argparse.Namespace) -> int:
    """Transfer from parsed CLI arguments."""
    try:
        transfer(args.from_id, args.to_id, parse_money(args.amount),
                 args.note)
    except BankError as exc:
        return _err(exc)
    print(f"Transferred {format_money(parse_money(args.amount))} from "
          f"account [{args.from_id}] to account [{args.to_id}].")
    return 0


def cmd_balance(args: argparse.Namespace) -> int:
    """Show a balance from parsed CLI arguments."""
    try:
        cents = balance(args.id)
    except BankError as exc:
        return _err(exc)
    print(f"Account [{args.id}] balance: {format_money(cents)}")
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    """Show an account's history from parsed CLI arguments."""
    try:
        rows = account_history(args.id)
    except BankError as exc:
        return _err(exc)
    if not rows:
        print(f"No transactions for account [{args.id}].")
        return 0
    for t in rows:
        print(f"[{t['id']}] {t['date']} {t['type']}: {t['amount']} "
              f"(balance after: {t['balance_after']})"
              + (f" — {t['note']}" if t["note"] else ""))
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """List accounts from parsed CLI arguments."""
    accounts = list_accounts()
    if not accounts:
        print("No accounts yet.")
        return 0
    for a in accounts:
        print(f"[{a['id']}] {a['holder']} — {a['type']} — "
              f"balance {a['balance']} (opened {a['created']})")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    """Show dashboard statistics from parsed CLI arguments."""
    s = stats()
    print(f"Accounts: {s['accounts']} | Transactions: {s['transactions']} "
          f"| Total balance: {s['total_balance']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="banking.py",
        description="Banking Management Simulator — accounts, deposits, "
                    "withdrawals, transfers and transaction histories.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("create", help="Open a new account.")
    p.add_argument("holder", help="Account holder's full name.")
    p.add_argument("--type", choices=ACCOUNT_TYPES, default="savings",
                   help="Account type (default: savings).")
    p.add_argument("--opening", default="0",
                   help="Opening balance, e.g. 1000.50 (default: 0).")
    p.set_defaults(func=cmd_create)

    p = sub.add_parser("deposit", help="Deposit money into an account.")
    p.add_argument("id", type=int, help="Account id.")
    p.add_argument("amount", help="Amount, e.g. 500.25.")
    p.add_argument("--note", default="", help="Note for the transaction.")
    p.set_defaults(func=cmd_deposit)

    p = sub.add_parser("withdraw", help="Withdraw money from an account.")
    p.add_argument("id", type=int, help="Account id.")
    p.add_argument("amount", help="Amount, e.g. 200.00.")
    p.add_argument("--note", default="", help="Note for the transaction.")
    p.set_defaults(func=cmd_withdraw)

    p = sub.add_parser("transfer", help="Transfer money between accounts.")
    p.add_argument("from_id", type=int, help="Source account id.")
    p.add_argument("to_id", type=int, help="Destination account id.")
    p.add_argument("amount", help="Amount, e.g. 250.00.")
    p.add_argument("--note", default="", help="Note for the transaction.")
    p.set_defaults(func=cmd_transfer)

    p = sub.add_parser("balance", help="Show an account's balance.")
    p.add_argument("id", type=int, help="Account id.")
    p.set_defaults(func=cmd_balance)

    p = sub.add_parser("history", help="Show an account's transactions.")
    p.add_argument("id", type=int, help="Account id.")
    p.set_defaults(func=cmd_history)

    p = sub.add_parser("list", help="List all accounts.")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("stats", help="Show dashboard statistics.")
    p.set_defaults(func=cmd_stats)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the command-line app."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
