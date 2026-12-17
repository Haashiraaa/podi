"""Stores a scan setup in the database for the scheduler to run (the API can do this too).

It takes the same settings as the scanner command (.env: TIMEFRAME, MIN_VOLUME, TOP_N,
TELEGRAM_BOT_TOKEN, ...), so a setup that works with `python -m scripts.scanner` works here:

    python -m scripts.add_setup --email you@example.com --name main
    python -m scripts.add_setup --email you@example.com --name test-run --top 20 --dry-run

--dry-run stores a setup that prints its signals instead of sending them. Otherwise the bot
token goes into the account's "telegram" notifier channel, encrypted (needs ENCRYPTION_KEY:
python -m scripts.setup.encryption_key), and the setup sends there. An existing "telegram"
channel is reused as it is. An account created here has no password: sign up through the API
with the same email instead if you want to log in.
"""

from __future__ import annotations

import argparse
import os
import sys

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.src.db import queries
from backend.src.db.orm.tables import NotifierChannel, ScanSetup, User
from backend.src.db.session import create_session
from backend.src.notifiers.channels import seal, split_settings
from backend.src.schemas import PluginChoice, ScanConfig
from scripts import scanner

NO_LOGIN = "!"  # not a valid password hash: nobody can log in with it
CHANNEL_NAME = "telegram"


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


def telegram_channel(session: Session, user: User, config: ScanConfig) -> tuple[ScanConfig, NotifierChannel]:
    """The account's telegram channel (made from the config's settings if it has none), and
    the config without its secrets."""
    kind = config.notifier.name
    public, secret = split_settings(kind, config.notifier.settings)
    channel = next((c for c in queries.user_channels(session, user.id) if c.name == CHANNEL_NAME), None)
    channel = channel or queries.add_channel(session, user.id, CHANNEL_NAME, kind, public, seal(secret))
    return config.model_copy(update={"notifier": PluginChoice(name=kind, settings=public)}), channel


def store(session: Session, args: argparse.Namespace, config: ScanConfig) -> ScanSetup:
    user = queries.user_by_email(session, args.email) or queries.add_user(session, args.email, NO_LOGIN)
    channel = None
    if config.notifier.name == "telegram":
        config, channel = telegram_channel(session, user, config)
    setup = queries.add_setup(session, user.id, args.name, config)
    setup.channel_id = channel.id if channel else None
    return setup


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = config_for(args)
    if scanner.needs_telegram(config):
        sys.exit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID, or use --dry-run")
    with create_session() as session:
        try:
            setup = store(session, args, config)
        except IntegrityError:
            sys.exit(f"{args.email} already has a setup named {args.name!r}")
        session.commit()
    print(f"stored setup {setup.id} ({args.name}, {config.timeframe}) for {args.email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
