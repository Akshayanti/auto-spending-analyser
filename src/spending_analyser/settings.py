"""The person's settings, stored as a readable YAML file."""

from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict, List


@dataclass
class Settings:
    currency: str = "CZK"
    #: Transactions above this are highlighted in reports.
    large_transaction: float = 2000
    #: How many months the trend charts cover.
    history_months: int = 12
    #: How many days apart both sides of a transfer may be.
    max_transfer_days: int = 2
    #: Also show the totals in these currencies (needs internet).
    also_show: List[str] = field(default_factory=list)
    #: {account number: {"name": ..., "kind": "current" or "savings"}}
    accounts: Dict[str, Dict[str, str]] = field(default_factory=dict)
    email_from: str = ""
    email_to: str = ""
    email_server: str = "smtp.gmail.com"
    email_port: int = 465
    #: Send the report by itself when a new month is added.
    email_automatically: bool = False

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Settings":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def account_kinds(self) -> Dict[str, str]:
        return {n: a.get("kind", "current") for n, a in self.accounts.items()}

    def account_name(self, number: str) -> str:
        return self.accounts.get(number, {}).get("name") or number
