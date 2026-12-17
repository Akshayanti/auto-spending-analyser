import io
import os
import time
import zipfile

import pytest

from make_samples import CURRENT, SAVINGS, card, draw_statement
from spending_analyser import mailer
from spending_analyser.machine import Machine
from spending_analyser.service import Service


def find(service, month, payee):
    return next(t for t in service.store.load().transactions_in(month) if t.payee == payee)


def test_samples_become_reports(filled):
    ledger = filled.store.load()
    assert ledger.months == [f"2026-0{m}" for m in range(6, 0, -1)]
    assert all(s.is_balanced for s in ledger.statements)
    assert {a["kind"] for a in ledger.settings.accounts.values()} == {"current", "savings"}
    june = ledger.summary("2026-06")
    assert june.income == 55000
    assert june.put_aside == 8000
    page = filled.report_path("2026-06").read_text()
    assert "June 2026" in page and "Compared with May 2026" in page and "<svg" in page
    # A report has to work offline and tell nobody that it was opened.
    assert "http" not in page


def test_importing_twice_changes_nothing(filled, samples):
    before = len(filled.store.load().transactions)
    result = filled.import_files([("again.pdf", (samples / "2026-01-current.pdf").read_bytes())])
    assert result[0].already_imported
    assert len(filled.store.load().transactions) == before


def test_identical_purchases_on_one_statement_both_count(service, tmp_path):
    path = tmp_path / "s.pdf"
    draw_statement(path, CURRENT, 2026, 1, 0, [card(1, 50, "A"), card(1, 50, "A")])
    service.import_files([("s.pdf", path.read_bytes())])
    ledger = service.store.load()
    assert ledger.summary("2026-01").expenses == 100
    assert len({t.id for t in ledger.transactions}) == 2


def test_bad_file_does_not_stop_the_others(service, samples):
    results = service.import_files(
        [("bad.pdf", b"nope"), ("good.pdf", (samples / "2026-01-current.pdf").read_bytes())]
    )
    assert results[0].error and results[1].statement


def test_correcting_one_or_all(filled):
    txn = find(filled, "2026-03", "MODRY OBCHUDEK")
    filled.set_category("2026-03", txn.id, "Gifts", always=False)
    same = [t for t in filled.store.load().transactions if t.payee == "MODRY OBCHUDEK"]
    assert [t.category for t in same].count("Gifts") == 1

    filled.set_category("2026-03", txn.id, "Shopping - Toys", always=True)
    same = [t for t in filled.store.load().transactions if t.payee == "MODRY OBCHUDEK"]
    assert {t.category for t in same} == {"Shopping - Toys"}
    assert "Toys" in filled.report_path("2026-06").read_text()


def test_watched_folder(service, samples, tmp_path):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    service.machine.watch_folder = str(downloads)
    statement = downloads / "statement.PDF"
    statement.write_bytes((samples / "2026-01-current.pdf").read_bytes())
    (downloads / "invoice.pdf").write_bytes(b"something else")
    assert service.check_watch_folder() == 0, "a file that just arrived may be incomplete"

    old = time.time() - 60
    for path in downloads.iterdir():
        os.utime(path, (old, old))
    assert service.check_watch_folder() == 1
    assert service.notices == ["Added 1 new statement from your Downloads folder."]
    assert service.check_watch_folder() == 0
    assert statement.exists()


def test_backup_moves_everything_but_the_password(filled, tmp_path):
    filled.store.save_email_password("secret")
    txn = find(filled, "2026-03", "MODRY OBCHUDEK")
    filled.set_category("2026-03", txn.id, "Gifts", always=True)
    backup = filled.store.create_backup()
    assert b"email-password" not in backup

    other = Service(Machine(data_folder=str(tmp_path / "other"), set_up=True))
    other.store.restore_backup(io.BytesIO(backup))
    assert find(other, "2026-03", "MODRY OBCHUDEK").category == "Gifts"
    assert other.store.load().months == filled.store.load().months
    assert other.store.email_password() == ""


@pytest.mark.parametrize(
    "name",
    ["../evil.txt", "settings/../../evil", "/etc/x", "other/file", "settings/email-password"],
)
def test_restore_refuses_foreign_files(service, tmp_path, name):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("settings/settings.yaml", "currency: EUR")
        archive.writestr(name, "x")
    with pytest.raises(ValueError):
        service.store.restore_backup(buffer)
    assert service.store.settings().currency == "CZK"


def test_emails_once_when_a_new_month_arrives(service, samples, monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "send", lambda *a: sent.append(a) or "me@example.com")
    settings = service.store.settings()
    settings.email_automatically = True
    service.store.save_settings(settings)
    files = [(p.name, p.read_bytes()) for p in sorted(samples.glob("*current.pdf"))]
    service.import_files(files)
    service.import_files(files)
    assert len(sent) == 1 and "June 2026" in sent[0][2]


def test_email_problems_do_not_lose_the_import(service, samples):
    settings = service.store.settings()
    settings.email_automatically = True
    service.store.save_settings(settings)
    service.import_files([("a.pdf", (samples / "2026-01-current.pdf").read_bytes())])
    assert service.store.load().months == ["2026-01"]
    assert "not emailed" in service.notices[0]


def test_savings_statements_are_not_counted_twice(filled):
    months = filled.store.load()
    assert all(t.account != SAVINGS for t in months.transactions_in("2026-01"))
