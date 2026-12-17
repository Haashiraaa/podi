"""Errors worth reading later (a failed scan, a server error), saved with their tracebacks.

One JSON object per line in ERROR_LOG_DIR/errors_log.jsonl (default logs/), via haashi's
JsonlErrorLogger: safe when the scheduler and several API workers write at once, rotated
at 5 MB with 5 old files kept. Read it with `tail logs/errors_log.jsonl` or jq.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from haashi.utility import JsonlErrorLogger

from backend.src.config import get_settings

MAX_BYTES = 5_000_000
BACKUPS = 5

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_error_log() -> JsonlErrorLogger:
    log_dir = Path(get_settings().error_log_dir).expanduser().resolve()
    return JsonlErrorLogger(log_dir, max_bytes=MAX_BYTES, backups=BACKUPS)


def record_error(exc: BaseException, context: str) -> None:
    """Saves the error. Never raises: a logging problem must not hide the real error."""
    try:
        get_error_log().log_error(exc, context=context)
    except Exception as problem:
        log.warning("could not save an error to the error log: %s", problem)
