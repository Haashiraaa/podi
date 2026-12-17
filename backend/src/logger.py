"""The one logger every podi module uses, as in Kairon: haashi's Logger, whose errors can be
saved with their tracebacks to the shared error log.

    from backend.src.logger import logger, report_error
    logger.info("scan done")
    report_error("scan failed", exc, context="scheduler: setup 3 scan")

Messages are plain strings (use f-strings). Lines go to stderr as
`2026-12-17 20:30:06 [INFO] podi: message`, in colour on a terminal; LOG_LEVEL picks the lowest
level shown and LOG_JSON=true prints JSON lines instead. The error log is one JSON object per line in ERROR_LOG_DIR/errors_log.jsonl
(default logs/), via haashi's JsonlErrorLogger: safe when the scheduler and several API
workers write at once, rotated at 5 MB with 5 old files kept.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from haashi.utility import JsonlErrorLogger, Logger

from backend.src.config import get_settings

MAX_BYTES = 5_000_000
BACKUPS = 5


@lru_cache(maxsize=1)
def get_error_log() -> JsonlErrorLogger:
    log_dir = Path(get_settings().error_log_dir).expanduser().resolve()
    return JsonlErrorLogger(log_dir, max_bytes=MAX_BYTES, backups=BACKUPS)


def make_logger() -> Logger:
    settings = get_settings()
    return Logger(level=settings.log_level, name="podi", show_time=True, json=settings.log_json)


logger = make_logger()


def report_error(message: str, exc: BaseException, context: str) -> None:
    """Shows the error and saves it to the error log. Never raises: a problem with the log
    must not hide the real error."""
    try:
        logger.error(message, exception=exc, save_to_json=True, context=context, error_logger=get_error_log())
    except Exception as problem:
        logger.error(f"{message}: {exc} (not saved to the error log: {problem})")
