"""Unit tests for the Banking Management Simulator service layer
(banking.py).

Run from the project folder with:

    pip install -r requirements-dev.txt
    pytest

Tests use a temporary data file (``banking.DATA_FILE`` is pointed at
``tmp_path``), so they never touch the real ``banking.json``.
"""

from __future__ import annotations

import json

import pytest

import banking


@pytest.fixture(autouse=True)
def isolated_data_file(tmp_path, monkeypatch):
    """Point the service at a fresh temporary data file per test."""
    monkeypatch.setattr(banking, "DATA_FILE", str(tmp_path / "banking.json"))


def test_create_account_defaults_and_opening_balance():
    """A new account gets an id, today's date and its opening balance."""
    account = banking.create_account("Ayesha Khan")
    assert account["id"] == 1
    assert account["type"] == "savings"
    assert account["balance_cents"] == 0
    funded = banking.create_account("Bilal Ahmed", "current",
                                    banking.parse_money("5000.25"))
    assert funded["balance_cents"] == 500025
    # The opening balance is recorded as a transaction.
    assert banking.account_history(2)[0]["type"] == "account-opening"


def test_create_account_rejects_bad_input():
    """Blank holders, unknown types and negative openings are refused."""
    with pytest.raises(banking.BankError, match="name is required"):
        banking.create_account("   ")
    with pytest.raises(banking.BankError, match="Invalid account type"):
        banking.create_account("Ayesha", "offshore")
    with pytest.raises(banking.BankError, match="cannot be negative"):
        banking.create_account("Ayesha", "savings", -100)


def test_parse_money_is_exact_integer_cents():
    """Decimal parsing is exact: 0.1 + 0.2 must equal 0.30, not 0.3000...4."""
    assert banking.parse_money("0.10") + banking.parse_money("0.20") == 30
    assert banking.parse_money("1500.50") == 150050
    assert banking.parse_money("100") == 10000
    assert banking.parse_money("0.01") == 1
    with pytest.raises(banking.BankError, match="invalid amount"):
        banking.parse_money("abc")
    with pytest.raises(banking.BankError, match="negative"):
        banking.parse_money("-5")
    with pytest.raises(banking.BankError, match="two decimal"):
        banking.parse_money("10.999")
    assert banking.format_money(150050) == "Rs 1,500.50"
    assert banking.format_money(0) == "Rs 0.00"


def test_deposit_and_withdraw_update_balance():
    """Deposits add and withdrawals subtract, in integer cents."""
    banking.create_account("Ayesha Khan", "savings",
                           banking.parse_money("1000"))
    txn = banking.deposit(1, banking.parse_money("250.50"), "Salary")
    assert txn["type"] == "deposit"
    assert txn["balance_after_cents"] == 125050
    txn = banking.withdraw(1, banking.parse_money("50.25"), "ATM")
    assert txn["balance_after_cents"] == 120025
    assert banking.balance(1) == 120025


def test_deposit_withdraw_reject_bad_amounts_and_missing_accounts():
    """Zero/negative amounts and missing accounts are refused."""
    banking.create_account("Ayesha Khan")
    with pytest.raises(banking.BankError, match="greater than zero"):
        banking.deposit(1, 0)
    with pytest.raises(banking.BankError, match="greater than zero"):
        banking.withdraw(1, -500)
    with pytest.raises(banking.BankError, match="No account"):
        banking.deposit(9, 100)
    with pytest.raises(banking.BankError, match="No account"):
        banking.balance(9)


def test_withdraw_refuses_overdraft():
    """No overdraft: withdrawing more than the balance fails and the
    balance is unchanged."""
    banking.create_account("Ayesha Khan", "savings",
                           banking.parse_money("100"))
    with pytest.raises(banking.BankError, match="Insufficient funds"):
        banking.withdraw(1, banking.parse_money("100.01"))
    assert banking.balance(1) == 10000


def test_transfer_moves_money_both_sides():
    """A transfer debits one account, credits the other, and records
    both sides with matching amounts."""
    banking.create_account("Ayesha Khan", "savings",
                           banking.parse_money("1000"))
    banking.create_account("Bilal Ahmed", "current",
                           banking.parse_money("500"))
    out_txn, in_txn = banking.transfer(1, 2, banking.parse_money("250.25"))
    assert out_txn["type"] == "transfer-out"
    assert in_txn["type"] == "transfer-in"
    assert out_txn["amount_cents"] == in_txn["amount_cents"] == 25025
    assert banking.balance(1) == 74975
    assert banking.balance(2) == 75025


def test_transfer_rejects_same_account_missing_and_insufficient():
    """Same-account, missing-account and overdraft transfers fail
    without moving any money."""
    banking.create_account("Ayesha Khan", "savings",
                           banking.parse_money("100"))
    banking.create_account("Bilal Ahmed")
    with pytest.raises(banking.BankError, match="same account"):
        banking.transfer(1, 1, 100)
    with pytest.raises(banking.BankError, match="No account"):
        banking.transfer(1, 9, 100)
    with pytest.raises(banking.BankError, match="Insufficient funds"):
        banking.transfer(1, 2, banking.parse_money("100.01"))
    assert banking.balance(1) == 10000
    assert banking.balance(2) == 0


def test_account_history_newest_first_with_formatted_amounts():
    """History is newest first, with formatted money strings."""
    banking.create_account("Ayesha Khan", "savings",
                           banking.parse_money("1000"))
    banking.deposit(1, banking.parse_money("500"))
    banking.withdraw(1, banking.parse_money("200"))
    rows = banking.account_history(1)
    assert [t["type"] for t in rows] == ["withdrawal", "deposit",
                                         "account-opening"]
    assert rows[0]["amount"] == "Rs 200.00"
    assert rows[0]["balance_after"] == "Rs 1,300.00"
    with pytest.raises(banking.BankError, match="No account"):
        banking.account_history(9)


def test_stats_totals():
    """Stats count accounts/transactions and total the balances."""
    banking.create_account("Ayesha Khan", "savings",
                           banking.parse_money("1000.50"))
    banking.create_account("Bilal Ahmed", "current",
                           banking.parse_money("499.50"))
    stats = banking.stats()
    assert stats["accounts"] == 2
    assert stats["transactions"] == 2
    assert stats["total_balance_cents"] == 150000
    assert stats["total_balance"] == "Rs 1,500.00"


def test_load_data_survives_corrupted_file(tmp_path, monkeypatch):
    """A corrupted banking.json starts empty instead of crashing."""
    bad_file = tmp_path / "banking.json"
    bad_file.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(banking, "DATA_FILE", str(bad_file))
    assert banking.load_data() == banking.empty_store()
    assert banking.list_accounts() == []


def test_save_and_load_round_trip():
    """Saved accounts load back exactly."""
    banking.create_account("Round trip", "savings", 12345)
    stored = json.loads(open(banking.DATA_FILE, encoding="utf-8").read())
    assert stored["accounts"][0]["balance_cents"] == 12345
    assert banking.list_accounts()[0]["holder"] == "Round trip"
