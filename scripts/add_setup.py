"""Stores a scan setup in the database for the scheduler to run, until the API can do it.

It takes the same settings as the scanner command (.env: TIMEFRAME, MIN_VOLUME, TOP_N,
TELEGRAM_BOT_TOKEN, ...), so a setup that works with `python -m scripts.scanner` works here:

    python -m scripts.add_setup --email you@example.com --name main
    python -m scripts.add_setup --email you@example.com --name test-run --top 20 --dry-run

--dry-run stores a setup that prints its signals instead of sending them. The account is
created if it does not exist; it cannot log in until sign-up arrives with the API.
"""

from __future__ import annotations

import argparse
import os
import sys

from sqlalchemy.exc import IntegrityError

from backend.src.db import queries
from backend.src.db.session import create_session
from backend.src.schemas import ScanConfig
from scripts import scanner

NO_LOGIN = "!"  # not a valid password hash: nobody can log in with it


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Store a scan setup for the scheduler.")
    ap.add_argument("--email", required=True, help="the account it belongs to")
    ap.add_argument("--name", required=True, help="a name for the setup, unique per account")
    ap.add_argument("--top", type=int, help="cap the number of coins (biggest volume first)")
    ap.add_argument("--dry-run", action="store_true", help="print signals instead of sending them")
    return ap.parse_args(argv)


def config_for(args: argparse.Namespace) -> ScanConfig:
    flags = (["--top", str(args.top)] if args.top else []) + (["--dry-run"] if args.dry_run else [])
    return scanner.config_from_env(os.environ, scanner.parse_args(flags))


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = config_for(args)
    if scanner.needs_telegram(config):
        sys.exit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID, or use --dry-run")
    with create_session() as session:
        user = queries.user_by_email(session, args.email) or queries.add_user(session, args.email, NO_LOGIN)
        try:
            setup = queries.add_setup(session, user.id, args.name, config)
        except IntegrityError:
            sys.exit(f"{args.email} already has a setup named {args.name!r}")
        session.commit()
    print(f"stored setup {setup.id} ({args.name}, {config.timeframe}) for {user.email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
