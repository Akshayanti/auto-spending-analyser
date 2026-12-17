from datetime import date

import pytest

from make_samples import CURRENT, Row, card, draw_statement
from spending_analyser.banks import StatementError, read_statement
from spending_analyser.banks.raiffeisenbank_cz import RaiffeisenbankCZ, parse_money


def draw(tmp_path, rows, **options):
    path = tmp_path / "statement.pdf"
    draw_statement(path, CURRENT, 2026, 3, 1000.0, rows, **options)
    return read_statement(path)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("1,234.56", 1234.56),
        ("1 234.56", 1234.56),
        ("-1\xa0234,56", -1234.56),
        ("9,99", 9.99),
        ("12,345,678.90", 12345678.90),
    ],
)
def test_parse_money_reads_every_style_the_bank_prints(text, expected):
    assert parse_money(text) == expected


def test_each_transaction_keeps_its_own_date(tmp_path):
    statement = draw(
        tmp_path, [card(2, 10, "A; X; CZE"), card(9, 20, "B; X; CZE"), card(30, 30, "C; X; CZE")]
    )
    assert [(t.date.day, t.amount, t.payee) for t in statement.transactions] == [
        (2, -10, "A"),
        (9, -20, "B"),
        (30, -30, "C"),
    ]


def test_header_and_balance(tmp_path):
    statement = draw(tmp_path, [Row(1, 500, "Payment", "Incoming payment"), card(2, 99.5, "A")])
    assert statement.account == CURRENT
    assert (statement.period_start, statement.period_end) == (date(2026, 3, 1), date(2026, 3, 31))
    assert (statement.opening_balance, statement.closing_balance) == (1000.0, 1400.5)
    assert statement.is_balanced and not statement.is_savings


def test_statement_over_several_pages(tmp_path):
    statement = draw(tmp_path, [card(1 + i % 28, 1 + i, f"Shop{i}") for i in range(35)])
    assert len(statement.transactions) == 35
    assert statement.is_balanced


def test_card_payment_shows_the_shop_not_the_cardholder(tmp_path):
    txn = draw(tmp_path, [card(3, 250, "KAVARNA; PRAHA; CZE", "-10.00 EUR")]).transactions[0]
    assert txn.payee == "KAVARNA"
    assert (txn.amount, txn.currency, txn.counterparty_name) == (-250, "CZK", "")


def test_transfer_keeps_the_other_account(tmp_path):
    row = Row(3, -100, "Payment", "Single payment", "19-123456789/0100", "Somebody", "Thanks")
    txn = draw(tmp_path, [row]).transactions[0]
    assert (txn.counterparty_account, txn.payee, txn.description) == (
        "19-123456789/0100",
        "Somebody",
        "Thanks",
    )


def test_fee_is_its_own_transaction(tmp_path):
    statement = draw(tmp_path, [Row(3, -1000, "Cash", "ATM withdrawal", fee=40)])
    assert [(t.amount, t.kind) for t in statement.transactions] == [
        (-1000, "ATM withdrawal"),
        (-40, "Fee"),
    ]
    assert statement.is_balanced


def test_other_currency_and_savings(tmp_path):
    assert draw(tmp_path, [card(1, 5, "A")], currency="EUR").transactions[0].currency == "EUR"
    savings = draw(tmp_path, [Row(1, 5, "Interest", "Credit interest")], savings=True)
    assert savings.is_savings and savings.transactions[0].amount == 5


def test_czech_header():
    text = (
        "Výpis ze spořicího účtu: 1111111111 CZK\nPoř. č. výpisu: 10 za období: 1. 10. 2026 - 31. 10. 2026\n"
        "Číslo účtu: 1111111111/5500 CZK\nPočáteční zůstatek: 101 000.50\nKonečný zůstatek: 224 215.32\n"
    )
    reader = RaiffeisenbankCZ()
    assert reader.recognises(text)
    statement = reader._read_header(text)
    assert statement.is_savings
    assert (statement.opening_balance, statement.closing_balance) == (101000.5, 224215.32)


def test_missing_transaction_is_noticed(tmp_path):
    statement = draw(tmp_path, [card(1, 10, "A"), card(2, 20, "B")])
    statement.transactions.pop()
    assert statement.is_balanced is False and statement.difference == -20


def test_unreadable_files_are_explained(tmp_path):
    path = tmp_path / "x.pdf"
    path.write_bytes(b"not a pdf")
    with pytest.raises(StatementError, match="could not be opened"):
        read_statement(path)
    draw_statement(path, "1111111111/0100", 2026, 1, 0, [])
    with pytest.raises(StatementError, match="not a statement from a supported bank"):
        read_statement(path)
