"""Sends reports by email."""

import smtplib
import ssl
from email.message import EmailMessage

from .settings import Settings


class EmailError(Exception):
    """The email was not sent. The message is shown to the user."""


def send(
    settings: Settings,
    password: str,
    subject: str,
    html: str,
    attachment: bytes = b"",
    filename: str = "",
) -> str:
    """Send an email and return who it went to."""
    if not settings.email_from or not password:
        raise EmailError("Add your email address and app password in Settings first.")
    recipient = settings.email_to or settings.email_from
    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = subject, settings.email_from, recipient
    message.set_content("Open the attached report in your browser.")
    message.add_alternative(html, subtype="html")
    if attachment:
        message.add_attachment(attachment, maintype="text", subtype="html", filename=filename)

    secure = ssl.create_default_context()
    try:
        if settings.email_port == 465:
            server: smtplib.SMTP = smtplib.SMTP_SSL(
                settings.email_server, settings.email_port, timeout=30, context=secure
            )
        else:
            server = smtplib.SMTP(settings.email_server, settings.email_port, timeout=30)
        with server:
            if settings.email_port != 465:
                server.starttls(context=secure)
            server.login(settings.email_from, password)
            server.send_message(message)
    except smtplib.SMTPAuthenticationError as error:
        raise EmailError(
            "The email address or app password was not accepted. Gmail needs an app "
            "password, not your normal one."
        ) from error
    except (smtplib.SMTPException, OSError) as error:
        raise EmailError(
            "The email could not be sent. Check your internet connection and email settings."
        ) from error
    return recipient
