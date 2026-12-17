"""Decides which category each transaction belongs to."""

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .models import (
    INCOME,
    INTERNAL_TRANSFER,
    OTHER,
    SAVINGS_MICRO,
    SAVINGS_MOVEMENTS,
    Transaction,
)

#: Categories the calculations rely on, so they cannot be removed.
BUILT_IN = [INCOME, INTERNAL_TRANSFER, SAVINGS_MOVEMENTS, OTHER]


def normalise(text: str) -> str:
    """Lower-case without accents: statements mix "Spořicí" and "Sporici"."""
    plain = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return " ".join(plain.casefold().split())


def _keyword_pattern(keyword: str) -> "re.Pattern[str]":
    """Match at the start of a word, so "rent" does not match "current".

    Keywords of up to three letters must be the whole word, or "bus" would
    match "business".
    """
    word = re.escape(normalise(keyword))
    return re.compile(rf"(?<!\w){word}" + (r"(?!\w)" if len(keyword) <= 3 else ""))


@dataclass
class CategoryRules:
    keywords: Dict[str, List[str]] = field(default_factory=dict)
    payees: Dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # Longest first, so "Bolt Food" wins over "Bolt" in any order.
        self._patterns: List[Tuple[str, "re.Pattern[str]"]] = [
            (category, _keyword_pattern(word))
            for category, word in sorted(
                ((c, w) for c, words in self.keywords.items() for w in words if w.strip()),
                key=lambda pair: -len(pair[1]),
            )
        ]
        self._payees = {normalise(k): v for k, v in self.payees.items()}

    @property
    def names(self) -> List[str]:
        return sorted({*self.keywords, *self.payees.values(), *BUILT_IN}, key=str.casefold)

    def for_payee(self, payee: str) -> Optional[str]:
        return self._payees.get(normalise(payee))

    def find(self, text: str, only: Optional[str] = None) -> Optional[str]:
        plain = normalise(text)
        for category, pattern in self._patterns:
            if (only is None or category == only) and pattern.search(plain):
                return category
        return None


def account_key(account: str) -> str:
    """Compare account numbers regardless of dashes and leading zeros."""
    number, _, bank = account.partition("/")
    return f"{number.replace('-', '').lstrip('0')}/{bank}"


def categorise(
    transactions: Iterable[Transaction],
    rules: CategoryRules,
    corrections: Dict[str, str],
    accounts: Dict[str, str],
    max_transfer_days: int = 2,
) -> None:
    """Set the category of every transaction, in place.

    Args:
        transactions: Transactions from all accounts
        rules: The person's keywords and payee rules
        corrections: Category by transaction id, set by hand
        accounts: The person's own accounts, as {number: "current"|"savings"}
        max_transfer_days: How far apart both sides of a transfer may be
    """
    transactions = list(transactions)
    kinds = {account_key(number): kind for number, kind in accounts.items()}
    paired = _find_transfer_pairs(transactions, kinds, max_transfer_days)
    for txn in transactions:
        txn.category = (
            corrections.get(txn.id)
            or rules.for_payee(txn.payee)
            # Before own accounts: micro savings also go to one, but are shown
            # apart. They move both ways, so also before calling it income.
            or rules.find(f"{txn.payee} {txn.description} {txn.kind}", only=SAVINGS_MICRO)
            or _transfer_category(txn, kinds, paired)
            or _by_rules(txn, rules)
        )


def _transfer_category(txn: Transaction, kinds: Dict[str, str], paired: Set[int]) -> Optional[str]:
    other_side = kinds.get(account_key(txn.counterparty_account))
    if other_side == "savings":
        return SAVINGS_MOVEMENTS
    if other_side or id(txn) in paired:
        return INTERNAL_TRANSFER
    return None


def _by_rules(txn: Transaction, rules: CategoryRules) -> str:
    text = f"{txn.counterparty_name} {txn.description}"
    if txn.amount > 0:
        return INCOME
    # The bank's own wording comes second: it says how, not what for.
    return rules.find(text) or rules.find(txn.kind) or OTHER


def _find_transfer_pairs(
    transactions: List[Transaction], kinds: Dict[str, str], max_days: int
) -> Set[int]:
    """Find equal and opposite amounts between two of the person's accounts.

    Only for transactions that do not say who the other side is. When they do,
    that decides it, and an equal amount elsewhere is a coincidence.
    """
    anonymous = sorted(
        (t for t in transactions if not t.counterparty_account and account_key(t.account) in kinds),
        key=lambda t: t.date,
    )
    paired: Set[int] = set()
    for i, first in enumerate(anonymous):
        if id(first) in paired:
            continue
        for second in anonymous[i + 1 :]:
            if (second.date - first.date).days > max_days:
                break
            if (
                id(second) not in paired
                and first.account != second.account
                and first.currency == second.currency
                and abs(first.amount + second.amount) < 0.01
            ):
                paired.update((id(first), id(second)))
                break
    return paired
