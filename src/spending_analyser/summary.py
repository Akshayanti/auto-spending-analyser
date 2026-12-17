"""Adds categorised transactions up into monthly summaries."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, Iterable, List, Optional, Tuple

from .models import INCOME, INTERNAL_TRANSFER, SAVINGS_PREFIX, Transaction


@dataclass
class CategoryTotal:
    name: str
    amount: float
    transactions: List[Transaction]

    @property
    def parent(self) -> str:
        return self.name.split(" - ")[0]

    @property
    def child(self) -> str:
        return self.name.split(" - ", 1)[-1]


@dataclass
class CategoryGroup:
    """A parent category with its children, e.g. Shopping."""

    name: str
    children: List[CategoryTotal]

    @property
    def amount(self) -> float:
        return sum(c.amount for c in self.children)

    @property
    def count(self) -> int:
        return sum(len(c.transactions) for c in self.children)


@dataclass
class MonthSummary:
    month: str
    currency: str
    income: float = 0.0
    expenses: float = 0.0
    put_aside: float = 0.0
    income_transactions: List[Transaction] = field(default_factory=list)
    expense_categories: List[CategoryTotal] = field(default_factory=list)
    savings_categories: List[CategoryTotal] = field(default_factory=list)
    transfers: List[Transaction] = field(default_factory=list)
    other_currencies: List[Transaction] = field(default_factory=list)

    @property
    def net(self) -> float:
        return self.income - self.expenses

    @property
    def savings_rate(self) -> float:
        return self.net / self.income * 100 if self.income > 0 else 0.0

    @property
    def counted(self) -> List[Transaction]:
        """Transactions that are part of the totals."""
        return sorted(
            self.income_transactions
            + [
                t for c in self.expense_categories + self.savings_categories for t in c.transactions
            ],
            key=lambda t: t.date,
        )

    @property
    def dated_amounts(self) -> Dict[str, List[Tuple[date, float]]]:
        """What each total is made of, signed so that it adds up to the total."""

        def spent(categories: List[CategoryTotal]) -> List[Tuple[date, float]]:
            return [(t.date, -t.amount) for c in categories for t in c.transactions]

        income = [(t.date, t.amount) for t in self.income_transactions]
        expenses = spent(self.expense_categories)
        return {
            "income": income,
            "expenses": expenses,
            "put_aside": spent(self.savings_categories),
            "net": income + [(day, -amount) for day, amount in expenses],
        }

    @property
    def groups(self) -> List[CategoryGroup]:
        return _group(self.expense_categories) + _group(self.savings_categories)

    @property
    def expense_groups(self) -> List[CategoryGroup]:
        return _group(self.expense_categories)


def _group(totals: List[CategoryTotal]) -> List[CategoryGroup]:
    children: Dict[str, List[CategoryTotal]] = defaultdict(list)
    for total in totals:
        children[total.parent].append(total)
    groups = [CategoryGroup(name, items) for name, items in children.items()]
    return sorted(groups, key=lambda g: -g.amount)


def _totals(transactions: Iterable[Transaction]) -> List[CategoryTotal]:
    by_name: Dict[str, List[Transaction]] = defaultdict(list)
    for txn in transactions:
        by_name[txn.category].append(txn)
    # Signed, so a refund lowers its category and money taken back out of
    # savings lowers what was put aside.
    totals = [CategoryTotal(n, -sum(t.amount for t in ts), ts) for n, ts in by_name.items()]
    return sorted(totals, key=lambda c: -c.amount)


def summarise(month: str, transactions: Iterable[Transaction], currency: str) -> MonthSummary:
    """Summarise one month of transactions from current accounts."""
    summary = MonthSummary(month, currency)
    expenses, savings = [], []
    for txn in sorted(transactions, key=lambda t: t.date):
        if txn.category == INTERNAL_TRANSFER:
            summary.transfers.append(txn)
        elif txn.currency != currency:
            summary.other_currencies.append(txn)
        elif txn.category == INCOME:
            summary.income_transactions.append(txn)
        elif txn.category.startswith(SAVINGS_PREFIX):
            savings.append(txn)
        else:
            expenses.append(txn)

    summary.expense_categories = _totals(expenses)
    summary.savings_categories = _totals(savings)
    summary.income = sum(t.amount for t in summary.income_transactions)
    summary.expenses = sum(c.amount for c in summary.expense_categories)
    summary.put_aside = sum(c.amount for c in summary.savings_categories)
    return summary


def previous_months(month: str, count: int) -> List[str]:
    """The last `count` calendar months up to and including `month`."""
    year, number = map(int, month.split("-"))
    index = year * 12 + number - 1
    return [f"{i // 12}-{i % 12 + 1:02d}" for i in range(index - count + 1, index + 1)]


@dataclass
class Change:
    name: str
    before: float
    now: float

    @property
    def difference(self) -> float:
        return self.now - self.before

    @property
    def percent(self) -> Optional[float]:
        return self.difference / abs(self.before) * 100 if self.before else None


def category_changes(now: MonthSummary, before: MonthSummary) -> List[Change]:
    current = {c.name: c.amount for c in now.expense_categories}
    earlier = {c.name: c.amount for c in before.expense_categories}
    changes = [Change(n, earlier.get(n, 0.0), current.get(n, 0.0)) for n in {*current, *earlier}]
    return sorted(changes, key=lambda c: -c.difference)
