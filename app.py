#!/usr/bin/env python3
"""Banking Management Simulator — web UI (Flask).

Thin routes only: each handler parses and validates its HTTP input,
calls one service function from :mod:`banking`, then renders a page or
redirects. All rules (validation, ids, sorting, statuses) live in
``banking.py``; nothing about the domain is decided here.

Run it with:

    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser.
Set the PORT environment variable to use a different port.
The command-line app still works exactly as before: python3 banking.py --help
"""

import os
import sys

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import banking as svc

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-key")

APP_NAME = "Banking Management Simulator"
APP_TAGLINE = "Simulate accounts, deposits, withdrawals, transfers and transaction histories"


def _fmt(template: str, result: dict) -> str:
    """Fill ``{key}`` placeholders in ``template`` from ``result``."""
    if not isinstance(result, dict):
        return template
    out = template
    for key, value in result.items():
        out = out.replace("{" + str(key) + "}", str(value))
    return out


def _int_field(value: str | None, label: str) -> int:
    """Parse a required whole-number form field.

    Raises the service error on blank or non-numeric input.
    """
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        raise svc.BankError(f"{label} must be a whole number.")


def _int_field_opt(value: str | None, label: str) -> int | None:
    """Parse an optional whole-number form field; ``None`` when blank."""
    value = (value or "").strip()
    if not value:
        return None
    return _int_field(value, label)


def _int_list_field(value: str | None, label: str) -> list[int]:
    """Parse a comma-separated list of whole numbers."""
    parts = [p.strip() for p in (value or "").split(",") if p.strip()]
    try:
        return [int(p) for p in parts]
    except ValueError:
        raise svc.BankError(f"{label} must be comma-separated whole "
                          "numbers, e.g. 1,2,3.")


def _str_list_field(value: str | None, label: str) -> list[str]:
    """Parse a ``;``-separated list of strings."""
    parts = [p.strip() for p in (value or "").split(";") if p.strip()]
    if not parts:
        raise svc.BankError(f"{label} is required.")
    return parts


@app.context_processor
def inject_globals() -> dict:
    """Make the app name and tagline available to every template."""
    return {"app_name": APP_NAME, "app_tagline": APP_TAGLINE}



@app.route("/")
def index() -> str:
    """Dashboard: stat cards, forms and tables."""
    try:
        stats = svc.stats()
        accounts = svc.list_accounts()
    except svc.BankError as exc:
        flash(str(exc), "error")
        stats = {}
        accounts = []
    return render_template("index.html", stats=stats, accounts=accounts)



@app.route("/account/create", methods=["POST"])
def account_create() -> str:
    """Open account from the dashboard form, then go back."""
    try:
        holder = request.form.get("holder", "")
        account_type = request.form.get("account_type", "")
        initial_cents = svc.parse_money(request.form.get("initial_cents", "") or "0")
        result = svc.create_account(holder=holder, account_type=account_type, initial_cents=initial_cents)
    except svc.BankError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(_fmt("Opened {type} account [{id}] for {holder}.", result), "success")
    return redirect(url_for("index"))



@app.route("/account/deposit", methods=["POST"])
def account_deposit() -> str:
    """Deposit from the dashboard form, then go back."""
    try:
        account_id = _int_field(request.form.get("account_id", ""), "Account")
        amount_cents = svc.parse_money(request.form.get("amount_cents", ""))
        note = request.form.get("note", "")
        result = svc.deposit(account_id=account_id, amount_cents=amount_cents, note=note)
    except svc.BankError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(_fmt("Deposit recorded.", result), "success")
    return redirect(url_for("index"))



@app.route("/account/withdraw", methods=["POST"])
def account_withdraw() -> str:
    """Withdraw from the dashboard form, then go back."""
    try:
        account_id = _int_field(request.form.get("account_id", ""), "Account")
        amount_cents = svc.parse_money(request.form.get("amount_cents", ""))
        note = request.form.get("note", "")
        result = svc.withdraw(account_id=account_id, amount_cents=amount_cents, note=note)
    except svc.BankError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(_fmt("Withdrawal recorded.", result), "success")
    return redirect(url_for("index"))



@app.route("/account/transfer", methods=["POST"])
def account_transfer() -> str:
    """Transfer from the dashboard form, then go back."""
    try:
        from_id = _int_field(request.form.get("from_id", ""), "From account")
        to_id = _int_field(request.form.get("to_id", ""), "To account")
        amount_cents = svc.parse_money(request.form.get("amount_cents", ""))
        note = request.form.get("note", "")
        result = svc.transfer(from_id=from_id, to_id=to_id, amount_cents=amount_cents, note=note)
    except svc.BankError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(_fmt("Transfer completed.", result), "success")
    return redirect(url_for("index"))



@app.route("/account/history/<int:record_id>")
def account_history(record_id: int) -> str:
    """Show one account's balance and full transaction history."""
    try:
        history = svc.account_history(record_id)
        cents = svc.balance(record_id)
        account = next((a for a in svc.list_accounts()
                        if a["id"] == record_id), None)
    except svc.BankError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    if account is None:
        flash(f"No account with id {record_id}.", "error")
        return redirect(url_for("index"))
    return render_template("account.html", account=account,
                           history=history,
                           balance=svc.format_money(cents))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port)
