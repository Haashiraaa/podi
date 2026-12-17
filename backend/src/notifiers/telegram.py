"""Telegram bot messages."""

from __future__ import annotations

import logging
import time

import requests

from backend.src.exceptions.errors import NotifierNotConfigured
from backend.src.notifiers.base import Notifier
from backend.src.schemas import TelegramSettings

API_URL = "https://api.telegram.org"
ATTEMPTS = 5
TIMEOUT_S = 20

log = logging.getLogger(__name__)


class Telegram(Notifier):
    """Posts each signal to one Telegram chat through a bot."""

    name = "telegram"
    settings_model = TelegramSettings
    settings: TelegramSettings

    @property
    def configured(self) -> bool:
        return bool(self.settings.bot_token.get_secret_value() and self.settings.chat_id)

    def send(self, text: str) -> bool:
        if not self.configured:
            raise NotifierNotConfigured("Telegram needs a bot token and a chat id")
        for _ in range(ATTEMPTS):
            if self.attempt(text):
                time.sleep(self.settings.send_interval)
                return True
        return False

    def attempt(self, text: str) -> bool:
        """One try. Waits before returning False, so the caller can simply try again."""
        try:
            r = requests.post(self.url(), json={"chat_id": self.settings.chat_id, "text": text}, timeout=TIMEOUT_S)
        except requests.RequestException as exc:
            log.error("Telegram network error: %s", type(exc).__name__)
            time.sleep(3)
            return False
        if r.status_code == 200:
            return True
        time.sleep(retry_after(r))
        return False

    def url(self) -> str:
        return f"{API_URL}/bot{self.settings.bot_token.get_secret_value()}/sendMessage"


def retry_after(r: requests.Response) -> float:
    """Seconds to wait after a failed response: Telegram's own hint when rate limited."""
    if r.status_code == 429:
        return int(r.json().get("parameters", {}).get("retry_after", 5)) + 1
    log.error("Telegram error %s: %s", r.status_code, r.text[:200])
    return 2
