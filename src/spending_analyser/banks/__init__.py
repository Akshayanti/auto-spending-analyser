"""Bank readers. To add a bank, implement BankReader and list it in READERS."""

from pathlib import Path
from typing import Dict, List

import pdfplumber

from ..models import Statement
from .base import BankReader, StatementError
from .raiffeisenbank_cz import RaiffeisenbankCZ

READERS: List[BankReader] = [RaiffeisenbankCZ()]
READERS_BY_ID: Dict[str, BankReader] = {r.id: r for r in READERS}


def read_statement(path: Path) -> Statement:
    """Read a statement with whichever bank reader recognises it."""
    try:
        with pdfplumber.open(path) as pdf:
            text = pdf.pages[0].extract_text() or ""
    except Exception as error:
        raise StatementError(
            "This file could not be opened. Check that it is a PDF and has no password."
        ) from error

    for reader in READERS:
        if reader.recognises(text):
            return reader.read(path)
    supported = ", ".join(r.name for r in READERS)
    raise StatementError(f"This is not a statement from a supported bank ({supported}).")


__all__ = ["READERS", "READERS_BY_ID", "BankReader", "StatementError", "read_statement"]
