"""Data passed between the bank readers, the analysis and the reports."""

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional

INCOME = "Income"
OTHER = "Other"
INTERNAL_TRANSFER = "Internal Transfer"
SAVINGS_PREFIX = "Savings - "
SAVINGS_MOVEMENTS = "Savings - Movements"
SAVINGS_MICRO = "Savings - Micro Savings"
SAVINGS_INVESTMENTS = "Savings - Investments"


@dataclass
class Transaction:
    """One statement line. Money leaving the account is negative."""

    date: date
    amount: float
    currency: str
    account: str
    kind: str = ""
    description: str = ""
    counterparty_name: str = ""
    counterparty_account: str = ""
    reference: str = ""
    category: str = ""
    id: str = ""

    @property
    def is_expense(self) -> bool:
        return self.amount < 0

    @property
    def abs_amount(self) -> float:
        return abs(self.amount)

    @property
    def month(self) -> str:
        return self.date.strftime("%Y-%m")

    @property
    def label(self) -> str:
        """What to show a person: who was paid and, if it adds anything, why."""
        parts = [self.counterparty_name, self.description]
        return " · ".join(p for p in parts if p) or self.kind or "Unknown"

    @property
    def payee(self) -> str:
        """Who the money went to or came from, without the town and country."""
        shop = self.description.split(";")[0].strip()
        return self.counterparty_name or shop or self.kind

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["date"] = self.date.isoformat()
        # Categories depend on rules that change, so they are never stored.
        del data["category"], data["id"]
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Transaction":
        return cls(**{**data, "date": date.fromisoformat(data["date"])})


@dataclass
class Statement:
    """Everything read from one statement file."""

    bank: str
    account: str
    currency: str
    period_start: date
    period_end: date
    is_savings: bool = False
    opening_balance: Optional[float] = None
    closing_balance: Optional[float] = None
    transactions: List[Transaction] = field(default_factory=list)

    @property
    def difference(self) -> Optional[float]:
        """How far the transactions are from explaining the balance change."""
        if self.opening_balance is None or self.closing_balance is None:
            return None
        total = sum(t.amount for t in self.transactions)
        return round(self.closing_balance - self.opening_balance - total, 2)

    @property
    def is_balanced(self) -> Optional[bool]:
        return None if self.difference is None else abs(self.difference) < 0.01

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["period_start"] = self.period_start.isoformat()
        data["period_end"] = self.period_end.isoformat()
        data["transactions"] = [t.to_dict() for t in self.transactions]
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Statement":
        return cls(
            **{
                **data,
                "period_start": date.fromisoformat(data["period_start"]),
                "period_end": date.fromisoformat(data["period_end"]),
                "transactions": [Transaction.from_dict(t) for t in data["transactions"]],
            }
        )
