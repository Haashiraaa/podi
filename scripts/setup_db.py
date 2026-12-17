"""Create or drop the podi databases in one command.

The two databases come from DATABASE_URL (main) and TEST_DATABASE_URL (test), read from the
environment or .env. Pick one with --main or --test; with neither, both are used.

    python -m scripts.setup_db                      # create both (skips any that exist)
    python -m scripts.setup_db --test               # create only the test database
    python -m scripts.setup_db --drop --test        # drop only the test database
    python -m scripts.setup_db --reset              # drop both, then create both
    python -m scripts.setup_db --reset --main --migrate   # fresh main database with every table

Dropping the main database asks you to type its name first (or pass --yes): it deletes all data.

The user in the URLs must be allowed to create databases. If it does not exist yet, pass an
admin connection and the script creates it, with the password from the URL:

    python -m scripts.setup_db --admin-url postgresql+psycopg://postgres:PASSWORD@localhost/postgres
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import Connection, create_engine, text
from sqlalchemy.engine import URL, make_url

from backend.src.config import Settings

Ask = Callable[[str], str]


@dataclass(frozen=True)
class Target:
    """One database to act on."""

    label: str  # "main" or "test"
    url: URL

    @property
    def name(self) -> str:
        return self.url.database or ""


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Create or drop the main and test databases.")
    action = ap.add_mutually_exclusive_group()
    action.add_argument("--drop", action="store_true", help="drop instead of create")
    action.add_argument("--reset", action="store_true", help="drop, then create")
    ap.add_argument("--main", action="store_true", help="only the main database (DATABASE_URL)")
    ap.add_argument("--test", action="store_true", help="only the test database (TEST_DATABASE_URL)")
    ap.add_argument("--migrate", action="store_true", help="run alembic upgrade head on the main database")
    ap.add_argument("--admin-url", help="connect as this user to create the app user and databases")
    ap.add_argument("--yes", action="store_true", help="drop the main database without asking")
    return ap.parse_args(argv)


def pick_targets(args: argparse.Namespace, settings: Settings) -> list[Target]:
    both = not (args.main or args.test)
    chosen = [("main", settings.database_url, args.main or both),
              ("test", settings.test_database_url, args.test or both)]
    missing = [label for label, url, wanted in chosen if wanted and not url]
    if missing:
        names = " and ".join("DATABASE_URL" if m == "main" else "TEST_DATABASE_URL" for m in missing)
        sys.exit(f"{names} not set. Add it to .env (see .env.example).")
    return [Target(label, make_url(url)) for label, url, wanted in chosen if wanted]


def check_test_name(targets: list[Target]) -> None:
    for t in targets:
        if t.label == "test" and not t.name.endswith("_test"):
            sys.exit(f"The test database name must end in _test (got {t.name!r}): tests wipe it.")


def admin_connection(target: Target, admin_url: str | None) -> Connection:
    """A connection to the server's 'postgres' database, outside any transaction."""
    url = make_url(admin_url) if admin_url else target.url.set(database="postgres")
    return create_engine(url, isolation_level="AUTOCOMMIT").connect()


def quote(conn: Connection, name: str) -> str:
    return conn.dialect.identifier_preparer.quote(name)


def exists(conn: Connection, name: str) -> bool:
    return bool(conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}))


def ensure_role(conn: Connection, url: URL) -> None:
    """Creates the app user from the URL if it is missing (needs an admin connection)."""
    found = conn.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :n"), {"n": url.username})
    if found:
        return
    password = (url.password or "").replace("'", "''")
    conn.execute(text(f"CREATE ROLE {quote(conn, url.username or '')} LOGIN CREATEDB PASSWORD '{password}'"))
    print(f"created user {url.username}")


def create(conn: Connection, target: Target) -> None:
    if exists(conn, target.name):
        print(f"{target.label}: {target.name} already exists")
        return
    owner = quote(conn, target.url.username or "")
    conn.execute(text(f"CREATE DATABASE {quote(conn, target.name)} OWNER {owner}"))
    print(f"{target.label}: created {target.name}")


def drop(conn: Connection, target: Target) -> None:
    if not exists(conn, target.name):
        print(f"{target.label}: {target.name} does not exist")
        return
    conn.execute(text(f"DROP DATABASE {quote(conn, target.name)} WITH (FORCE)"))
    print(f"{target.label}: dropped {target.name}")


def confirm_drop(target: Target, args: argparse.Namespace, ask: Ask) -> bool:
    """The main database holds real data: dropping it needs --yes or its name typed back."""
    if target.label != "main" or args.yes:
        return True
    answer = ask(f"This deletes every row in {target.name}. Type its name to go on: ")
    return answer.strip() == target.name


def act(target: Target, args: argparse.Namespace, ask: Ask) -> None:
    with admin_connection(target, args.admin_url) as conn:
        if args.admin_url:
            ensure_role(conn, target.url)
        if (args.drop or args.reset) and confirm_drop(target, args, ask):
            drop(conn, target)
        elif args.drop or args.reset:
            print(f"{target.label}: not dropped")
            return
        if not args.drop:
            create(conn, target)


def migrate() -> int:
    print("main: alembic upgrade head")
    return subprocess.call([sys.executable, "-m", "alembic", "upgrade", "head"])


def main(argv: list[str] | None = None, ask: Ask = input) -> int:
    args = parse_args(argv)
    targets = pick_targets(args, Settings())
    check_test_name(targets)
    for target in targets:
        act(target, args, ask)
    wants_migrate = args.migrate and not args.drop and any(t.label == "main" for t in targets)
    return migrate() if wants_migrate else 0


if __name__ == "__main__":
    sys.exit(main())
