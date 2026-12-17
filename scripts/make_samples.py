"""Draws made-up statements in the bank's layout, for the demo and the tests.

Everybody and every account number here is invented.
"""

import random
import sys
from calendar import monthrange
from datetime import date
from pathlib import Path
from typing import List, NamedTuple

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

CURRENT = "1111111111/5500"
SAVINGS = "2222222222/5500"
ROWS_PER_PAGE = 10


class Row(NamedTuple):
    day: int
    amount: float
    category: str
    kind: str
    account: str = ""
    name: str = ""
    message: str = ""
    card: bool = False
    original: str = ""
    fee: float = 0


def draw_statement(
    path: Path,
    account: str,
    year: int,
    month: int,
    opening: float,
    rows: List[Row],
    savings: bool = False,
    currency: str = "CZK",
) -> float:
    """Write a statement PDF and return its closing balance."""
    closing = round(opening + sum(r.amount - r.fee for r in rows), 2)
    pdf = Canvas(str(path), pagesize=A4, invariant=True)
    height = A4[1]

    def text(x: float, y: float, value: str, right: bool = False) -> None:
        pdf.setFont("Helvetica", 8)
        (pdf.drawRightString if right else pdf.drawString)(x, height - y, value)

    number = account.split("/")[0]
    title = (
        f"Savings Account Statement: {number} {currency}"
        if savings
        else f"Statement of current acc. {number} {currency}"
    )
    last = monthrange(year, month)[1]
    chunks = [rows[i : i + ROWS_PER_PAGE] for i in range(0, len(rows), ROWS_PER_PAGE)] or [[]]
    for page, chunk in enumerate(chunks):
        text(561, 30, title, right=True)
        text(
            561,
            50,
            f"Statement No.: {month} for period: 1. {month}. {year} - {last}. {month}. {year}",
            right=True,
        )
        top = 90.0
        if page == 0:
            income = sum(r.amount for r in rows if r.amount > 0)
            header = [
                ("Account Number:", f"{account} {currency}"),
                ("Account Name:", "Jana Example"),
                ("Starting Balance:", f"{opening:,.2f}"),
                ("Total Credits:", f"{income:,.2f}"),
                ("Total Debits:", f"{opening + income - closing:,.2f}"),
                ("Closing Balance:", f"{closing:,.2f}"),
            ]
            for i, (label, value) in enumerate(header):
                text(34, 115 + i * 15, label)
                text(272, 115 + i * 15, value, right=True)
            text(357, 145, "Jana Example")
            # The real layout prints the postcode level with a balance.
            text(357, 145 + 15, "110 00")
            top = 330.0
        for i, columns in enumerate(
            [
                ("Date", "Transaction Category", "Transaction Type", "VS", "Amount"),
                ("Value Date", "Account Number", "Message", "KS", "Original Amount"),
                ("Transaction", "Account Name", "Note", "SS", "Exchange Rate"),
            ]
        ):
            for x, value in zip((37, 100, 207, 362), columns):
                text(x, top + i * 13, value)
            text(557, top + i * 13, columns[4], right=True)
        text(478, top, "Fee", right=True)
        for i, r in enumerate(chunk):
            y = top + 45 + i * 40
            day = f"{r.day}. {month}. {year}"
            unit = "" if savings else f" {currency}"
            for x, value in ((37, day), (100, r.category), (207, r.kind)):
                text(x, y, value)
            text(557, y, f"{r.amount:,.2f}{unit}", right=True)
            if r.fee:
                text(478, y, f"{-r.fee:,.2f}", right=True)
            text(37, y + 11, day)
            text(100, y + 11, r.account)
            text(37, y + 22, f"{year % 100}{month:02d}{page:02d}{i:04d}")
            text(100, y + 22, "JANA EXAMPLE" if r.card else r.name)
            if r.card:
                text(207, y + 11, "KS:1178")
                text(207, y + 20, "PK: 555555XXXXXX1234")
                text(207, y + 29, r.message)
            else:
                text(207, y + 22, r.message)
            if r.original:
                text(557, y + 11, r.original, right=True)
        pdf.showPage()
    pdf.save()
    return closing


def card(day: int, amount: float, shop: str, original: str = "") -> Row:
    return Row(
        day, -amount, "Card payment", "Card payment", message=shop, card=True, original=original
    )


def month_rows(random_: random.Random, month: int) -> List[Row]:
    def about(amount: float) -> float:
        return round(amount * random_.uniform(0.7, 1.3), 2)

    rows = [
        Row(
            1,
            -17500,
            "Standing order",
            "Standing order",
            "3333333333/0800",
            "Petr Landlord",
            "Rent",
        ),
        Row(5, -1890, "Payment", "Single payment", "4444444444/0100", "CEZ Prodej", "Elektrina"),
        Row(6, -649, "Payment", "Single payment", "5555555555/0300", "Vodafone", "Invoice"),
        Row(
            10,
            52000 + 500 * month,
            "Payment",
            "Incoming payment",
            "6666666666/0100",
            "Example Works s.r.o.",
            "Salary",
        ),
        Row(11, -6000, "Payment", "Single payment", SAVINGS, "Jana Example", "Monthly saving"),
        Row(12, -2000, "Payment", "Single payment", "7777777777/2010", "Portu", "Investment"),
        card(13, 259, "Netflix.com; Amsterdam; NLD", "-10.49 EUR"),
    ]
    for shop, price, times in [
        ("ALBERT 0123; PRAHA 4; CZE", 640, 4),
        ("LIDL DEKUJE ZA NAKUP; PRAHA; CZE", 820, 3),
        ("Wolt; Praha 8; CZE", 390, 3),
        ("CAFE EXAMPLE; BRNO; CZE", 165, 4),
        ("DPP METRO; PRAHA; CZE", 40, 4),
        ("Alza.cz; Praha 7; CZE", 1450, 1),
        ("LEKARNA U SLUNCE; PRAHA; CZE", 280, 1),
        ("KINO LUCERNA; PRAHA; CZE", 440, 1),
        ("MODRY OBCHUDEK; PRAHA; CZE", 310, 2),
    ]:
        rows += [card(random_.randint(1, 28), about(price), shop) for _ in range(times)]
    if month % 4 == 0:
        rows.append(card(18, about(7200), "IKEA CESKA REPUBLIKA; PRAHA; CZE"))
        rows.append(
            Row(20, 1290, "Card payment", "Refund", message="Alza.cz; Praha 7; CZE", card=True)
        )
    return sorted(rows, key=lambda r: r.day)


def make_samples(folder: Path) -> None:
    random_ = random.Random(7)
    folder.mkdir(parents=True, exist_ok=True)
    balance, saved = 24000.0, 60000.0
    for month in range(1, 7):
        rows = month_rows(random_, month)
        balance = draw_statement(
            folder / f"2026-{month:02d}-current.pdf", CURRENT, 2026, month, balance, rows
        )
        interest = round(saved * 0.0025, 2)
        saved = draw_statement(
            folder / f"2026-{month:02d}-savings.pdf",
            SAVINGS,
            2026,
            month,
            saved,
            [
                Row(
                    11,
                    6000,
                    "Payment",
                    "Incoming payment",
                    CURRENT,
                    "Jana Example",
                    "Monthly saving",
                ),
                Row(
                    date(2026, month, 28).day,
                    interest,
                    "Interest",
                    "Credit interest",
                    message="Interest",
                ),
            ],
            savings=True,
        )


if __name__ == "__main__":
    make_samples(Path(sys.argv[1]))
