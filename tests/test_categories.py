from datetime import date

import pytest

from spending_analyser.categories import CategoryRules, categorise
from spending_analyser.models import Transaction
from spending_analyser.summary import category_changes, previous_months, summarise

ACCOUNTS = {"1/5500": "current", "2/5500": "current", "3/5500": "savings"}
RULES = CategoryRules(
    {
        "Transport": ["Bolt", "Bus"],
        "Food": ["Bolt Food"],
        "Rent": ["Rent"],
        "Savings - Micro Savings": ["Micro Savings"],
        "Fees": ["Account maintenance"],
    },
    {"Landlord": "Rent"},
)


def txn(amount=-100.0, description="", day=1, account="1/5500", **extra):
    made = Transaction(date(2026, 1, day), amount, "CZK", account, description=description, **extra)
    made.id = str(id(made))
    return made


def category(transaction, rules=RULES, corrections=None):
    categorise([transaction], rules, corrections or {}, ACCOUNTS)
    return transaction.category


@pytest.mark.parametrize(
    "description, expected",
    [
        ("BOLT.EU ride", "Transport"),
        ("Bolt Food Praha", "Food"),
        ("monthly rent", "Rent"),
        ("current account", "Other"),
        ("Business lunch", "Other"),
        ("nothing known", "Other"),
    ],
)
def test_keywords(description, expected):
    assert category(txn(description=description)) == expected


def test_keywords_ignore_accents():
    assert category(txn(description="Nájemné"), CategoryRules({"Rent": ["najemne"]})) == "Rent"


def test_priorities():
    assert category(txn(50, "Bolt refund")) == "Income"
    assert category(txn(counterparty_name="LANDLORD", description="Bolt")) == "Rent"
    assert category(txn(kind="Account maintenance")) == "Fees"
    assert category(txn(5, kind="Micro Savings")) == "Savings - Micro Savings"
    to_savings = txn(kind="Micro Savings", counterparty_account="3/5500")
    assert category(to_savings) == "Savings - Micro Savings"
    corrected = txn(description="Bolt")
    assert category(corrected, corrections={corrected.id: "Gifts"}) == "Gifts"


def test_own_accounts():
    assert category(txn(counterparty_account="2/5500")) == "Internal Transfer"
    assert category(txn(counterparty_account="0003/5500")) == "Savings - Movements"
    assert category(txn(counterparty_account="2/0100")) == "Other"


def test_pairs_need_two_own_accounts_and_no_known_other_side():
    pair = [txn(-500), txn(500, day=2, account="2/5500")]
    categorise(pair, RULES, {}, ACCOUNTS)
    assert {t.category for t in pair} == {"Internal Transfer"}

    coincidence = [txn(-500, counterparty_account="9/0100"), txn(500, day=2, account="2/5500")]
    categorise(coincidence, RULES, {}, ACCOUNTS)
    assert [t.category for t in coincidence] == ["Other", "Income"]

    too_late = [txn(-500), txn(500, day=9, account="2/5500")]
    categorise(too_late, RULES, {}, ACCOUNTS)
    assert "Internal Transfer" not in {t.category for t in too_late}


def with_category(amount, name, currency="CZK"):
    return Transaction(date(2026, 1, 1), amount, currency, "1/5500", category=name)


def test_summary_adds_up():
    summary = summarise(
        "2026-01",
        [
            with_category(1000, "Income"),
            with_category(-300, "Shopping - Books"),
            with_category(50, "Shopping - Books"),
            with_category(-100, "Shopping - Food"),
            with_category(-200, "Savings - Movements"),
            with_category(80, "Savings - Movements"),
            with_category(-999, "Internal Transfer"),
            with_category(-7, "Other", "EUR"),
        ],
        "CZK",
    )
    assert (summary.income, summary.expenses, summary.put_aside, summary.net) == (
        1000,
        350,
        120,
        650,
    )
    assert summary.savings_rate == 65
    assert [(g.name, g.amount, g.count) for g in summary.expense_groups] == [("Shopping", 350, 3)]
    assert len(summary.transfers) == len(summary.other_currencies) == 1


def test_empty_month_and_changes():
    empty = summarise("2026-01", [], "CZK")
    assert (empty.net, empty.savings_rate, empty.groups) == (0, 0, [])
    now = summarise("2026-02", [with_category(-30, "A")], "CZK")
    change = category_changes(now, empty)[0]
    assert (change.name, change.difference, change.percent) == ("A", 30, None)


def test_previous_months_crosses_the_year():
    assert previous_months("2026-02", 4) == ["2025-11", "2025-12", "2026-01", "2026-02"]
