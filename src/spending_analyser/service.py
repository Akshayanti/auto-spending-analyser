"""What the app can do, shared by the web pages and the command line."""

import logging
import threading
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from . import mailer, report
from .machine import Machine
from .money import month_name
from .store import ImportResult, Ledger, Store

logger = logging.getLogger(__name__)

WATCH_EVERY_SECONDS = 5
# Downloads this new may still be arriving.
SETTLE_SECONDS = 2


class Service:
    def __init__(self, machine: Machine) -> None:
        self.machine = machine
        self.store = Store(Path(machine.data_folder))
        self.lock = threading.RLock()
        self.notices: List[str] = []
        self._checked: Set[Tuple[str, int, int]] = set()

    def use_folder(self, folder: Path) -> None:
        with self.lock:
            self.store = Store(folder)
            self.machine.data_folder = str(self.store.folder)
            self._checked.clear()

    # --- statements and reports ----------------------------------------------

    def import_files(self, files: Iterable[Tuple[str, bytes]]) -> List[ImportResult]:
        with self.lock:
            before = set(self.store.load().months)
            results = [self.store.import_file(name, content) for name, content in files]
            added = [r.statement for r in results if r.statement and not r.already_imported]
            if not added:
                return results
            ledger = self.store.load()
            self.write_reports(ledger, since=min(f"{s.period_start:%Y-%m}" for s in added))
            new = sorted(set(ledger.months) - before)
            if new and ledger.settings.email_automatically:
                try:
                    self.email_report(new[-1])
                    self.notices.append(f"The {month_name(new[-1])} report was emailed.")
                except mailer.EmailError as error:
                    self.notices.append(f"The report was not emailed. {error}")
            return results

    def write_reports(self, ledger: Optional[Ledger] = None, since: str = "") -> None:
        """Write reports, including later months whose trends include `since`."""
        with self.lock:
            ledger = ledger or self.store.load()
            for month in ledger.months:
                if month < since:
                    continue
                context = report.build_context(ledger, month, self.store.cache_folder)
                folder = self.store.report_folder(month)
                folder.mkdir(parents=True, exist_ok=True)
                (folder / f"expense-report-{month}.html").write_text(
                    report.render_html(context), "utf-8"
                )
                (folder / f"transactions-{month}.md").write_text(
                    report.render_markdown(context), "utf-8"
                )

    def report_path(self, month: str) -> Path:
        return self.store.report_folder(month) / f"expense-report-{month}.html"

    def email_report(self, month: str) -> str:
        ledger = self.store.load()
        if month not in ledger.months:
            raise mailer.EmailError("There is no data for that month.")
        context = report.build_context(ledger, month, self.store.cache_folder)
        summary = context["summary"]
        subject = f"Spending report - {month_name(month)}"
        if summary.income > 0:
            subject += f" | {summary.savings_rate:.0f}% left over"
        return mailer.send(
            ledger.settings,
            self.store.email_password(),
            subject,
            report.render_email(context),
            report.render_html(context).encode(),
            self.report_path(month).name,
        )

    def set_category(self, month: str, transaction_id: str, category: str, always: bool) -> None:
        """Correct one transaction, or everything from the same payee."""
        with self.lock:
            ledger = self.store.load()
            txn = next((t for t in ledger.transactions_in(month) if t.id == transaction_id), None)
            if txn is None or not category.strip():
                raise ValueError("That transaction no longer exists.")
            corrections = self.store.corrections()
            if always:
                rules = ledger.rules
                rules.payees = {**rules.payees, txn.payee: category}
                self.store.save_rules(rules)
                # Otherwise an earlier one-off correction would win over the rule.
                same = {t.id for t in ledger.transactions if t.payee == txn.payee}
                corrections = {k: v for k, v in corrections.items() if k not in same}
            else:
                corrections[txn.id] = category
            self.store.save_corrections(corrections)
            self.write_reports(since="" if always else month)

    # --- watching a folder ---------------------------------------------------

    def check_watch_folder(self) -> int:
        """Import statements that appeared in the watched folder.

        Files are copied, never moved, and anything that is not a bank
        statement is left alone without comment.
        """
        if not self.machine.watch_folder:
            return 0
        found: Dict[str, bytes] = {}
        try:
            for path in Path(self.machine.watch_folder).glob("*.[pP][dD][fF]"):
                info = path.stat()
                key = (str(path), info.st_size, info.st_mtime_ns)
                if key in self._checked or time.time() - info.st_mtime < SETTLE_SECONDS:
                    continue
                found[path.name] = path.read_bytes()
                self._checked.add(key)
        except OSError:
            logger.warning("The watched folder cannot be read")
            return 0
        if not found:
            return 0
        results = self.import_files(found.items())
        added = [r for r in results if r.statement and not r.already_imported]
        if added:
            plural = "s" if len(added) > 1 else ""
            self.notices.append(
                f"Added {len(added)} new statement{plural} from your {Path(self.machine.watch_folder).name} folder."
            )
        return len(added)

    def watch_forever(self) -> None:
        while True:
            if self.machine.set_up:
                try:
                    self.check_watch_folder()
                except Exception:
                    logger.exception("Checking the watched folder failed")
            time.sleep(WATCH_EVERY_SECONDS)
