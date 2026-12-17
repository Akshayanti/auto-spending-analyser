import io
import json

import pytest

from spending_analyser.machine import Machine
from spending_analyser.web import create_app


@pytest.fixture
def client(filled):
    return create_app(filled).test_client()


def settings_form(service, **changes):
    s = service.store.settings()
    return {
        "currency": s.currency,
        "large_transaction": "2000",
        "history_months": "12",
        "max_transfer_days": "2",
        "account_number": list(s.accounts),
        "account_name": [a["name"] for a in s.accounts.values()],
        "account_kind": [a["kind"] for a in s.accounts.values()],
        **changes,
    }


@pytest.mark.parametrize(
    "page",
    [
        "/",
        "/month/2026-06",
        "/month/2026-06/report",
        "/categories",
        "/settings",
        "/setup",
        "/backup",
    ],
)
def test_pages_open(client, page):
    assert client.get(page).status_code == 200


@pytest.mark.parametrize("page", ["/month/2020-01", "/month/nonsense/report", "/nope"])
def test_missing_pages(client, page):
    assert client.get(page).status_code == 404


def test_first_run_leads_to_setup_and_is_remembered(service, samples, tmp_path):
    service.machine.set_up = False
    client = create_app(service).test_client()
    assert client.get("/").location == "/setup"
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    chosen = tmp_path / "chosen"
    form = {
        "data_folder": str(chosen),
        "watch_folder": str(downloads),
        "currency": "EUR",
        "email_from": "a@seznam.cz",
    }
    assert client.post("/setup", data=form).location == "/"
    assert client.get("/").status_code == 200
    remembered = Machine.load()
    assert (remembered.set_up, remembered.watch_folder, remembered.data_folder) == (
        True,
        str(downloads),
        str(chosen),
    )
    settings = service.store.settings()
    assert (settings.currency, settings.email_server) == ("EUR", "smtp.seznam.cz")


def test_setup_refuses_watching_its_own_data(service, tmp_path):
    service.machine.set_up = False
    client = create_app(service).test_client()
    data = tmp_path / "data"
    form = {"data_folder": str(data), "watch_folder": str(data / "statements")}
    assert client.post("/setup", data=form).location == "/setup"
    assert not service.machine.set_up


def test_restore_from_the_welcome_page(filled, service, tmp_path):
    backup = filled.store.create_backup()
    service.use_folder(tmp_path / "new")
    service.machine.set_up = False
    client = create_app(service).test_client()
    client.post("/restore", data={"backup": (io.BytesIO(backup), "b.zip")})
    assert b"June 2026" in client.get("/").data


def test_upload(service, samples):
    client = create_app(service).test_client()
    files = [
        (io.BytesIO((samples / "2026-01-current.pdf").read_bytes()), "a.pdf"),
        (io.BytesIO(b"x"), "bad.pdf"),
    ]
    page = client.post("/import", data={"files": files}, follow_redirects=True).data.decode()
    assert "Added 1 statement." in page and "bad.pdf: This file could not be opened" in page


def test_rename_category_follows_everywhere(client, filled):
    data = {
        "categories": [{"was": "Food Orders", "name": "Takeaway", "keywords": "Wolt,\n Foodora"}],
        "payees": [{"payee": "ALBERT 0123", "category": "Food Orders"}],
    }
    client.post("/categories", data={"data": json.dumps(data)})
    names = {
        t.category for t in filled.store.load().transactions if t.payee in ("Wolt", "ALBERT 0123")
    }
    assert names == {"Takeaway"}


def test_settings_are_saved(client, filled):
    form = settings_form(
        filled, large_transaction="5000", email_from="x@gmail.com", email_password="abcd efgh"
    )
    client.post("/settings", data=form)
    settings = filled.store.settings()
    assert settings.large_transaction == 5000 and len(settings.accounts) == 2
    assert filled.store.email_password() == "abcdefgh"
    assert b"abcdefgh" not in client.get("/settings").data


def test_other_websites_are_refused(client):
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 403
    assert client.post("/quit", headers={"Origin": "https://evil.example"}).status_code == 403


def test_descriptions_cannot_inject_html(service, tmp_path):
    from make_samples import CURRENT, card, draw_statement

    path = tmp_path / "s.pdf"
    draw_statement(path, CURRENT, 2026, 1, 0, [card(1, 5000, "<script>x</script>")])
    service.import_files([("s.pdf", path.read_bytes())])
    client = create_app(service).test_client()
    for page in ("/month/2026-01", "/month/2026-01/report"):
        assert b"<script>x" not in client.get(page).data
