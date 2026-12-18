"""Sending email to users over SMTP, like Kairon. Works with any provider that gives you
SMTP details: Gmail with an app password, Brevo, Resend, Mailgun, your host's mailbox.

The wording of each email lives in mail/account.py.
"""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from backend.src.config import get_settings
from backend.src.exceptions.errors import MailError, MailNotConfigured
from backend.src.schemas import MailConfig, TokenPurpose

TIMEOUT_S = 15  # a stuck mail server cannot hold a request open for long
SSL_PORT = 465

PATHS = {
    TokenPurpose.PASSWORD_RESET: "/reset-password",
    TokenPurpose.EMAIL_VERIFY: "/verify-email",
}


def require_mail_config() -> MailConfig:
    config = get_settings().mail_config()
    if config is None:
        raise MailNotConfigured("MAIL_* settings are not filled in")
    return config


def link_for(config: MailConfig, purpose: TokenPurpose, token: str) -> str:
    """The token goes after '#', which browsers never send to a server, so it stays out of
    access logs and Referer headers. The web app reads it and posts it to the API."""
    return f"{config.base_url}{PATHS[purpose]}#token={token}"


def connect(config: MailConfig) -> smtplib.SMTP:
    """Port 465 speaks SSL from the start; any other port upgrades with STARTTLS."""
    context = ssl.create_default_context()
    if config.port == SSL_PORT:
        return smtplib.SMTP_SSL(config.host, config.port, timeout=TIMEOUT_S, context=context)
    server = smtplib.SMTP(config.host, config.port, timeout=TIMEOUT_S)
    server.starttls(context=context)
    return server


def build(config: MailConfig, to: str, subject: str, body: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = config.sender
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain=config.sender.rsplit("@", 1)[-1].rstrip(">"))
    msg.set_content(body)
    return msg


def send_mail(to: str, subject: str, body: str) -> None:
    """Send one plain-text email. Raises MailNotConfigured when MAIL_* is not filled in, and
    MailError when the server refuses it or the network fails."""
    config = require_mail_config()
    try:
        with connect(config) as server:
            server.login(config.user, config.password)
            server.send_message(build(config, to, subject, body))
    except (smtplib.SMTPException, OSError, ValueError) as exc:
        raise MailError(f"could not send mail: {type(exc).__name__}") from exc
