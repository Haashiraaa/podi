"""Sending email over SMTP (the server is faked: nothing leaves the machine)."""

from __future__ import annotations

import smtplib
from typing import Any

import pytest

from backend.src.exceptions.errors import MailError, MailNotConfigured
from backend.src.mail import sender
from backend.src.schemas import MailConfig, TokenPurpose
from tests.conftest import Outbox

CONFIG = MailConfig("smtp.test", 465, "me@podi.test", "pw", "podi <me@podi.test>", "https://podi.test")


def test_the_token_goes_after_the_hash() -> None:
    link = sender.link_for(CONFIG, TokenPurpose.PASSWORD_RESET, "abc")
    assert link == "https://podi.test/reset-password#token=abc"
    assert sender.link_for(CONFIG, TokenPurpose.EMAIL_VERIFY, "abc").endswith("/verify-email#token=abc")


def test_a_message_has_the_headers_mail_servers_expect() -> None:
    msg = sender.build(CONFIG, "you@example.com", "Hello", "Body")
    assert (msg["From"], msg["To"], msg["Subject"]) == ("podi <me@podi.test>", "you@example.com", "Hello")
    assert msg["Date"] and str(msg["Message-ID"]).endswith("@podi.test>")


def test_without_settings_nothing_is_sent() -> None:
    with pytest.raises(MailNotConfigured):
        sender.send_mail("you@example.com", "Hello", "Body")


def test_send_logs_in_and_sends(outbox: Outbox) -> None:
    sender.send_mail("you@example.com", "Hello", "Body")
    assert outbox.logins == [("me@podi.test", "mail-password")]
    assert [m["Subject"] for m in outbox.to("you@example.com")] == ["Hello"]


def test_a_refused_send_is_a_mail_error(outbox: Outbox) -> None:
    outbox.error = smtplib.SMTPRecipientsRefused({})
    with pytest.raises(MailError, match="SMTPRecipientsRefused"):
        sender.send_mail("you@example.com", "Hello", "Body")


class Recorder:
    def __init__(self, *args: object, **kwargs: object) -> None:
        self.args, self.kwargs, self.tls = args, kwargs, False

    def starttls(self, **kwargs: object) -> None:
        self.tls = True


@pytest.mark.parametrize(("port", "ssl_from_start"), [(465, True), (587, False)])
def test_port_465_uses_ssl_and_others_starttls(monkeypatch: pytest.MonkeyPatch, port: int,
                                               ssl_from_start: bool) -> None:
    monkeypatch.setattr(smtplib, "SMTP_SSL", type("Ssl", (Recorder,), {}))
    monkeypatch.setattr(smtplib, "SMTP", type("Plain", (Recorder,), {}))
    server: Any = sender.connect(MailConfig("smtp.test", port, "u", "p", "f@x.test", "https://x"))
    assert type(server).__name__ == ("Ssl" if ssl_from_start else "Plain")
    assert server.tls is not ssl_from_start
    assert server.kwargs["timeout"] == sender.TIMEOUT_S
