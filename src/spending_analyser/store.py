"""Keeps statements, settings and reports in one ordinary folder.

    statements/2026/2026-01_1234567890_CZK.pdf   imported statements
    reports/2026-01/                             finished reports
    settings/                                    categories and preferences
    .cache/                                      rebuilt when missing

Everything except .cache and the email password can be copied to another
computer, as a backup file or through GitHub, and carries on working there.
"""

import hashlib
import io
import json
import logging
import os
import re
import shutil
import tempfile
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from importlib import resources
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Dict, List, Optional, Tuple

import yaml

from .banks import READERS_BY_ID, StatementError, read_statement
from .categories import CategoryRules, categorise
from .models import Statement, Transaction
from .settings import Settings
from .summary import MonthSummary, summarise

logger = logging.getLogger(__name__)

PORTABLE_FOLDERS = ("statements", "reports", "settings")
PASSWORD_FILE = "email-password"
GITIGNORE = f"/.cache/\n/settings/{PASSWORD_FILE}\n.DS_Store\n"
MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


@dataclass
class ImportResult:
    filename: str
    statement: Optional[Statement] = None
    error: str = ""
    already_imported: bool = False


def default_folder() -> Path:
    return Path(os.environ.get("SPENDING_DATA") or Path.home() / "SpendingAnalyser")


def _write(path: Path, content: bytes, private: bool = False) -> None:
    """Replace a file in one step, so a crash cannot leave half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(handle, "wb") as file:
        file.write(content)
    os.chmod(temporary, 0o600 if private else 0o644)
    os.replace(temporary, path)


class Store:
    def __init__(self, folder: Optional[Path] = None) -> None:
        self.folder = Path(folder or default_folder()).expanduser().resolve()
        self.statements_folder = self.folder / "statements"
        self.reports_folder = self.folder / "reports"
        self.settings_folder = self.folder / "settings"
        self.cache_folder = self.folder / ".cache"
        for path in (self.statements_folder, self.reports_folder, self.settings_folder):
            path.mkdir(parents=True, exist_ok=True)
        os.chmod(self.folder, 0o700)
        _write(self.folder / ".gitignore", GITIGNORE.encode())

    # --- settings -----------------------------------------------------------

    def _load_yaml(self, name: str) -> Dict[str, Any]:
        path = self.settings_folder / name
        return (yaml.safe_load(path.read_text("utf-8")) or {}) if path.exists() else {}

    def _save_yaml(self, name: str, data: Dict[str, Any]) -> None:
        text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=1000)
        _write(self.settings_folder / name, text.encode())

    def settings(self) -> Settings:
        return Settings.from_dict(self._load_yaml("settings.yaml"))

    def save_settings(self, settings: Settings) -> None:
        self._save_yaml("settings.yaml", settings.to_dict())

    def rules(self) -> CategoryRules:
        data = self._load_yaml("categories.yaml")
        if not data:
            defaults = resources.files(__package__) / "defaults" / "categories.yaml"
            data = yaml.safe_load(defaults.read_text("utf-8"))
        return CategoryRules(data.get("keywords") or {}, data.get("payees") or {})

    def save_rules(self, rules: CategoryRules) -> None:
        self._save_yaml("categories.yaml", {"keywords": rules.keywords, "payees": rules.payees})

    def corrections(self) -> Dict[str, str]:
        return self._load_yaml("corrections.yaml")

    def save_corrections(self, corrections: Dict[str, str]) -> None:
        self._save_yaml("corrections.yaml", corrections)

    def email_password(self) -> str:
        path = self.settings_folder / PASSWORD_FILE
        return path.read_text("utf-8").strip() if path.exists() else ""

    def save_email_password(self, password: str) -> None:
        _write(self.settings_folder / PASSWORD_FILE, password.encode(), private=True)

    # --- statements ---------------------------------------------------------

    def import_file(self, filename: str, content: bytes) -> ImportResult:
        """Read a statement and file it under its month."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "statement.pdf"
            path.write_bytes(content)
            try:
                statement = read_statement(path)
            except StatementError as error:
                return ImportResult(filename, error=str(error))
            except Exception:
                logger.exception("Unexpected problem reading a statement")
                return ImportResult(
                    filename, error="This statement has a layout the app does not know yet."
                )

        number = re.sub(r"\D", "", statement.account.split("/")[0])
        start, end = statement.period_start, statement.period_end
        name = f"{end:%Y-%m}_{number}_{statement.currency}"
        if (start.year, start.month) != (end.year, end.month):
            name = f"{start:%Y-%m}_to_{name}"
        target = self.statements_folder / f"{end:%Y}" / f"{name}.pdf"
        already = target.exists() and target.read_bytes() == content
        if not already:
            _write(target, content)
            self._save_cache(target, statement)
        self._remember_account(statement)
        return ImportResult(filename, statement, already_imported=already)

    def _remember_account(self, statement: Statement) -> None:
        settings = self.settings()
        if statement.account not in settings.accounts:
            kind = "savings" if statement.is_savings else "current"
            settings.accounts[statement.account] = {
                "name": f"{kind.capitalize()} account ({statement.currency})",
                "kind": kind,
            }
            self.save_settings(settings)

    def _cache_path(self, pdf: Path) -> Path:
        digest = hashlib.sha256(pdf.read_bytes()).hexdigest()[:24]
        return self.cache_folder / "statements" / f"{digest}.json"

    def _save_cache(self, pdf: Path, statement: Statement) -> None:
        version = READERS_BY_ID[statement.bank].version
        data = {"version": version, "statement": statement.to_dict()}
        _write(self._cache_path(pdf), json.dumps(data, ensure_ascii=False).encode())

    def statements(self) -> List[Statement]:
        """Every imported statement, reading PDFs only when not yet cached."""
        found = []
        for pdf in sorted(self.statements_folder.rglob("*.pdf")):
            statement = self._load_cache(pdf)
            if statement is None:
                try:
                    statement = read_statement(pdf)
                except Exception:
                    logger.exception("Skipping unreadable statement %s", pdf.name)
                    continue
                self._save_cache(pdf, statement)
            found.append(statement)
        return found

    def _load_cache(self, pdf: Path) -> Optional[Statement]:
        path = self._cache_path(pdf)
        if not path.exists():
            return None
        data = json.loads(path.read_text("utf-8"))
        reader = READERS_BY_ID.get(data["statement"]["bank"])
        if reader is None or reader.version != data["version"]:
            return None
        return Statement.from_dict(data["statement"])

    # --- months -------------------------------------------------------------

    def load(self) -> "Ledger":
        return Ledger(self.statements(), self.settings(), self.rules(), self.corrections())

    def report_folder(self, month: str) -> Path:
        if not MONTH.match(month):
            raise ValueError(f"Not a month: {month}")
        return self.reports_folder / month

    # --- moving to another computer ------------------------------------------

    def create_backup(self) -> bytes:
        """A zip of everything worth keeping. Never contains the password."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in PORTABLE_FOLDERS:
                for path in sorted((self.folder / name).rglob("*")):
                    if path.is_file() and path.name != PASSWORD_FILE:
                        archive.write(path, path.relative_to(self.folder).as_posix())
        return buffer.getvalue()

    def restore_backup(self, source: BinaryIO) -> int:
        """Add a backup's files to this folder, returning how many."""
        try:
            archive = zipfile.ZipFile(source)
        except zipfile.BadZipFile as error:
            raise ValueError("This is not a backup file made by this app.") from error
        with archive:
            names = [n for n in archive.namelist() if not n.endswith("/")]
            for name in names:
                parts = PurePosixPath(name).parts
                if (
                    len(parts) < 2
                    or parts[0] not in PORTABLE_FOLDERS
                    or ".." in parts
                    or "\\" in name
                    or parts[-1] == PASSWORD_FILE
                ):
                    raise ValueError("This is not a backup file made by this app.")
            if not names:
                raise ValueError("This backup is empty.")
            for name in names:
                _write(self.folder / name, archive.read(name))
        shutil.rmtree(self.cache_folder, ignore_errors=True)
        return len(names)


class Ledger:
    """All transactions, categorised, at one moment."""

    def __init__(
        self,
        statements: List[Statement],
        settings: Settings,
        rules: CategoryRules,
        corrections: Dict[str, str],
    ) -> None:
        self.statements = statements
        self.settings = settings
        self.rules = rules
        self.transactions = _merge(statements)
        categorise(
            self.transactions,
            rules,
            corrections,
            settings.account_kinds(),
            settings.max_transfer_days,
        )
        kinds = settings.account_kinds()
        self._by_month: Dict[str, List[Transaction]] = defaultdict(list)
        for txn in self.transactions:
            # Savings accounts are the other side of "put aside"; counting
            # their statements too would count that money twice.
            if kinds.get(txn.account) != "savings":
                self._by_month[txn.month].append(txn)

    @property
    def months(self) -> List[str]:
        return sorted(self._by_month, reverse=True)

    def transactions_in(self, month: str) -> List[Transaction]:
        return sorted(self._by_month.get(month, []), key=lambda t: t.date)

    def summary(self, month: str) -> MonthSummary:
        return summarise(month, self._by_month.get(month, []), self.settings.currency)

    def statements_for(self, month: str) -> List[Statement]:
        return [
            s
            for s in self.statements
            if f"{s.period_start:%Y-%m}" <= month <= f"{s.period_end:%Y-%m}"
        ]


def _merge(statements: List[Statement]) -> List[Transaction]:
    """Combine statements, counting a transaction once if periods overlap.

    Two identical lines on one statement are two real transactions, so for
    each distinct line the highest count on any one statement is kept.
    """
    merged: Dict[str, Transaction] = {}
    for statement in statements:
        seen: Counter[Tuple[Any, ...]] = Counter()
        for txn in statement.transactions:
            key = (txn.account, txn.currency, txn.date, txn.reference, txn.amount, txn.kind)
            seen[key] += 1
            text = "|".join(map(str, (*key, seen[key])))
            txn.id = hashlib.sha256(text.encode()).hexdigest()[:16]
            merged.setdefault(txn.id, txn)
    return sorted(merged.values(), key=lambda t: t.date)
