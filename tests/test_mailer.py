import smtplib
from unittest.mock import MagicMock

import pytest

from spending_analyser import mailer
from spending_analyser.money import convert, format_money
from spending_analyser.settings import Settings

SETTINGS = Settings(email_from="a@example.com", email_to="b@example.com")


def test_sends_the_report_as_an_attachment(monkeypatch):
    server = MagicMock()
    server.__enter__.return_value = server
    monkeypatch.setattr(smtplib, "SMTP_SSL", lambda *a, **k: server)
    assert mailer.send(SETTINGS, "pw", "Hi", "<p>x</p>", b"<html>", "r.html") == "b@example.com"
    message = server.send_message.call_args[0][0]
    assert message["To"] == "b@example.com"
    assert [a.get_filename() for a in message.iter_attachments()] == ["r.html"]


def test_problems_are_explained(monkeypatch):
    with pytest.raises(mailer.EmailError, match="Settings"):
        mailer.send(Settings(), "", "s", "b")
    with pytest.raises(mailer.EmailError, match="internet"):
        mailer.send(SETTINGS, "pw", "s", "b")
    server = MagicMock()
    server.login.side_effect = smtplib.SMTPAuthenticationError(535, b"no")
    monkeypatch.setattr(smtplib, "SMTP_SSL", lambda *a, **k: server)
    with pytest.raises(mailer.EmailError, match="app password"):
        mailer.send(SETTINGS, "pw", "s", "b")


def test_money():
    assert format_money(-1234.5, "CZK") == "-1,234.50 Kč"
    assert format_money(-0.2, "EUR", 0) == "€0"
    assert convert(250, "CZK", ["EUR", "CZK", "XXX"], {"CZK": 1, "EUR": 25}) == ["€10"]
