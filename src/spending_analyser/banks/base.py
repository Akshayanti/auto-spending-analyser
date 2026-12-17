"""The interface every bank reader implements."""

from abc import ABC, abstractmethod
from pathlib import Path

from ..models import Statement


class StatementError(Exception):
    """A statement could not be read. The message is shown to the user."""


class BankReader(ABC):
    #: Short stable identifier, stored with every imported statement.
    id: str
    #: Name shown in the app.
    name: str
    #: Increase when parsing changes, so stored statements are read again.
    version: int = 1

    @abstractmethod
    def recognises(self, first_page_text: str) -> bool:
        """Whether a file whose first page has this text belongs to this bank."""

    @abstractmethod
    def read(self, path: Path) -> Statement:
        """Read a statement, raising StatementError if that is not possible."""
