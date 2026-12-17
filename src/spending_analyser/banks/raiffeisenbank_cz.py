"""Raiffeisenbank (Czech Republic) PDF statements.

Covers current and savings accounts in any currency, in English and Czech, in
both layouts the bank has used since November 2022. Each transaction is a block
of up to a few lines in fixed columns:

    date        | category             | type     | VS | fee | amount
    value date  | counterparty account | message  | KS |     | original amount
    reference   | counterparty name    | message  | SS |     | exchange rate

Text is read by column position, because the plain text of these PDFs
interleaves the columns and loses which block a line belongs to.
"""

import re
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pdfplumber

from ..models import Statement, Transaction
from .base import BankReader, StatementError

Word = Dict[str, Any]

DATE = re.compile(r"^(\d{1,2})\. ?(\d{1,2})\. ?(\d{4})$")
PERIOD = re.compile(r"(\d{1,2})\. ?(\d{1,2})\. ?(\d{4}) ?- ?(\d{1,2})\. ?(\d{1,2})\. ?(\d{4})")
MONEY = r"-?\d{1,3}(?:[,.\s]?\d{3})*[.,]\d{2}"
AMOUNT = re.compile(rf"^({MONEY})(?:\s+([A-Z]{{3}}))?$")
ACCOUNT = re.compile(r"(?:Account Number|Číslo účtu):\s*([\d-]+/\d{4})\s*([A-Z]{3})")
OPENING = re.compile(rf"(?:Starting Balance|Počáteční zůstatek):\s*({MONEY})")
CLOSING = re.compile(rf"(?:Closing Balance|Konečný zůstatek):\s*({MONEY})")
COUNTERPARTY = re.compile(r"^(?:\d+-)?\d+/\d{4}$")
SYMBOL_OR_CARD = re.compile(r"^(?:VS|KS|SS|PK):\s*\S*$")
FOREIGN_AMOUNT_PREFIX = re.compile(r"^[\d\s,.]+ [A-Z]{3}; ")

# Text of one block sits within this distance of its neighbours; the message
# printed after the last transaction is further away.
MAX_LINE_GAP = 22


def parse_money(text: str) -> float:
    """Read 1,234.56 / 1 234.56 / 1 234,56 - the bank has used all three."""
    digits = re.sub(r"\s", "", text)
    if re.search(r",\d{2}$", digits):
        digits = digits.replace(".", "").replace(",", ".")
    return float(digits.replace(",", ""))


class RaiffeisenbankCZ(BankReader):
    id = "raiffeisenbank-cz"
    name = "Raiffeisenbank (Czech Republic)"
    version = 1

    def recognises(self, first_page_text: str) -> bool:
        account = ACCOUNT.search(first_page_text)
        return bool(account and account.group(1).endswith("/5500"))

    def read(self, path: Path) -> Statement:
        with pdfplumber.open(path) as pdf:
            text = pdf.pages[0].extract_text() or ""
            statement = self._read_header(text)
            for page in pdf.pages:
                self._read_page(page, statement)
        return statement

    def _read_header(self, text: str) -> Statement:
        account, period = ACCOUNT.search(text), PERIOD.search(text)
        if not account or not period:
            raise StatementError("The account number or statement period is missing.")
        opening, closing = OPENING.search(text), CLOSING.search(text)
        d1, m1, y1, d2, m2, y2 = map(int, period.groups())
        title = text[: period.start()].lower()
        return Statement(
            bank=self.id,
            account=account.group(1),
            currency=account.group(2),
            period_start=date(y1, m1, d1),
            period_end=date(y2, m2, d2),
            is_savings="saving" in title or "spořic" in title,
            opening_balance=parse_money(opening.group(1)) if opening else None,
            closing_balance=parse_money(closing.group(1)) if closing else None,
        )

    def _read_page(self, page: Any, statement: Statement) -> None:
        words = page.extract_words(keep_blank_chars=True, x_tolerance=2)
        columns = self._find_columns(words)
        if not columns:
            return
        header_bottom, category_x, type_x, symbol_x, right_x = columns

        starts = self._block_starts(words, header_bottom, category_x, type_x, right_x)
        body = [w for w in words if w["top"] > header_bottom]
        for i, start in enumerate(starts):
            end = starts[i + 1]["top"] if i + 1 < len(starts) else page.height
            block = [w for w in body if start["top"] - 2 <= w["top"] < end - 2]
            statement.transactions.extend(
                self._read_block(
                    start, self._contiguous(block), statement, category_x, type_x, symbol_x, right_x
                )
            )

    @staticmethod
    def _find_columns(
        words: List[Word],
    ) -> Optional[Tuple[float, float, float, float, float]]:
        """Locate columns from the table header, the only row with a lone "VS"."""
        for vs in (w for w in words if w["text"].strip() == "VS"):
            row = sorted((w for w in words if abs(w["top"] - vs["top"]) < 3), key=lambda w: w["x0"])
            left = [w for w in row if w["x0"] < vs["x0"]]
            if len(left) == 3:
                below = [w for w in words if 0 <= w["top"] - vs["top"] < 30]
                return (
                    max(w["bottom"] for w in below if w["x0"] < vs["x1"]),
                    left[1]["x0"] - 2,
                    left[2]["x0"] - 2,
                    vs["x0"] - 2,
                    row[-1]["x1"] - 3,
                )
        return None

    @staticmethod
    def _block_starts(
        words: List[Word],
        top: float,
        category_x: float,
        type_x: float,
        right_x: float,
    ) -> List[Word]:
        """A block starts where a date, a category and an amount share a line.

        Value date lines can carry a date and the original amount, but never a
        category.
        """
        dates = [
            w
            for w in words
            if w["top"] > top - 2 and w["x0"] < category_x and DATE.match(w["text"].strip())
        ]
        amounts = [w for w in words if w["x1"] >= right_x and AMOUNT.match(w["text"].strip())]
        categories = [
            w
            for w in words
            if category_x <= w["x0"] < type_x and not COUNTERPARTY.match(w["text"].strip())
        ]

        def shares_line(date_word: Word, others: List[Word]) -> bool:
            return any(abs(w["top"] - date_word["top"]) < 3 for w in others)

        return [
            d
            for d in sorted(dates, key=lambda w: w["top"])
            if shares_line(d, amounts) and shares_line(d, categories)
        ]

    @staticmethod
    def _contiguous(block: List[Word]) -> List[Word]:
        kept: List[Word] = []
        for word in sorted(block, key=lambda w: (round(w["top"]), w["x0"])):
            if kept and word["top"] - kept[-1]["top"] > MAX_LINE_GAP:
                break
            kept.append(word)
        return kept

    @staticmethod
    def _read_block(
        start: Word,
        block: List[Word],
        statement: Statement,
        category_x: float,
        type_x: float,
        symbol_x: float,
        right_x: float,
    ) -> List[Transaction]:
        first_top = start["top"]

        def column(left: float, right: float) -> List[Tuple[float, str]]:
            return [(w["top"], w["text"].strip()) for w in block if left <= w["x0"] < right]

        amounts = [
            m.group(1)
            for w in block
            if abs(w["top"] - first_top) < 3 and w["x1"] >= right_x
            for m in [AMOUNT.match(w["text"].strip())]
            if m
        ]
        day, month, year = map(int, DATE.match(start["text"].strip()).groups())  # type: ignore[union-attr]

        account, name = "", ""
        category = ""
        for top, text in column(category_x, type_x):
            if abs(top - first_top) < 3:
                category = text
            elif COUNTERPARTY.match(text):
                account = text
            else:
                name = f"{name} {text}".strip()

        kind, message = "", []
        for top, text in column(type_x, symbol_x):
            if abs(top - first_top) < 3:
                kind = text
            elif not SYMBOL_OR_CARD.match(text):
                message.append(text)
        description = FOREIGN_AMOUNT_PREFIX.sub("", " ".join(message))

        # On card payments the name column holds the cardholder, not the shop.
        if any(SYMBOL_OR_CARD.match(t) and t.startswith("PK") for _, t in column(type_x, symbol_x)):
            name = ""

        reference = next((t for _, t in column(0, category_x) if t.isdigit()), "")
        transaction = Transaction(
            date=date(year, month, day),
            amount=parse_money(amounts[0]),
            currency=statement.currency,
            account=statement.account,
            kind=kind or category,
            description=description,
            counterparty_name=name,
            counterparty_account=account,
            reference=reference,
        )

        # A fee printed beside a transaction is charged on top of its amount.
        fees = [
            parse_money(w["text"])
            for w in block
            if abs(w["top"] - first_top) < 3
            and w["x0"] > symbol_x
            and w["x1"] < right_x
            and re.fullmatch(MONEY, w["text"].strip())
        ]
        return [transaction] + [
            replace(
                transaction,
                amount=-abs(fee),
                kind="Fee",
                description=f"Fee: {transaction.label}",
                counterparty_name="",
                counterparty_account="",
            )
            for fee in fees
            if fee
        ]
