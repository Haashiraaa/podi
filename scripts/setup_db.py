"""Create or drop the podi databases in one command.

The two databases come from DATABASE_URL (main) and TEST_DATABASE_URL (test), read from the
environment or .env. When either is missing, the script writes it at the top of .env first
(users podi and podi_test, each with its own password from `openssl rand`, on localhost:5432).
Pick one database with --main or --test; with neither, both are used.

    python -m scripts.setup_db --sudo --migrate     # first time on Linux: user, databases, tables
    python -m scripts.setup_db                      # create both (skips any that exist)
    python -m scripts.setup_db --test               # create only the test database
    python -m scripts.setup_db --drop --test        # drop only the test database
    python -m scripts.setup_db --reset              # drop both, then create both
    python -m scripts.setup_db --reset --main --migrate   # fresh main database with every table

Dropping the main database asks you to type its name first (or pass --yes): it deletes all data.

The user in the URLs must be allowed to create databases. If it does not exist yet, --sudo
creates it through `sudo -u postgres psql` (Linux), or --admin-url connects as an admin:

    python -m scripts.setup_db --admin-url postgresql+psycopg://postgres:PASSWORD@localhost/postgres
"""

from __future__ import annotations

import argparse
import os
import secrets
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import OperationalError, ProgrammingError

Ask = Callable[[str], str]

ENV_FILE = Path(".env")
# variable -> the database name, which is also its own user: each database has its own password
URL_KEYS = {"DATABASE_URL": "podi", "TEST_DATABASE_URL": "podi_test"}
PASSWORD_BYTES = 24  # 48 hex characters, safe in a URL without escaping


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
    ap.add_argument("--sudo", action="store_true", help="create the app user with sudo -u postgres psql")
    ap.add_argument("--yes", action="store_true", help="drop the main database without asking")
    return ap.parse_args(argv)


def pick_targets(args: argparse.Namespace, urls: dict[str, str]) -> list[Target]:
    both = not (args.main or args.test)
    chosen = [("main", urls.get("DATABASE_URL", ""), args.main or both),
              ("test", urls.get("TEST_DATABASE_URL", ""), args.test or both)]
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


def worker_copies(conn: Connection, target: Target) -> list[str]:
    """The per-worker databases `pytest -n auto` made from the test database (podi_gw0_test, ...)."""
    if target.label != "test":
        return []
    pattern = target.name.removesuffix("_test").replace("_", "\\_") + "\\_gw%\\_test"
    return list(conn.scalars(text("SELECT datname FROM pg_database WHERE datname LIKE :p"), {"p": pattern}))


def drop(conn: Connection, target: Target) -> None:
    for name in worker_copies(conn, target):
        conn.execute(text(f"DROP DATABASE {quote(conn, name)} WITH (FORCE)"))
        print(f"{target.label}: dropped {name}")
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


def migrate(target: Target) -> int:
    print(f"{target.label}: alembic upgrade head")
    env = os.environ | {"DATABASE_URL": target.url.render_as_string(hide_password=False)}
    return subprocess.call([sys.executable, "-m", "alembic", "upgrade", "head"], env=env)


def current_urls(env_file: Path) -> dict[str, str]:
    """The URL variables that are set, from the environment first, then .env."""
    saved = dotenv_values(env_file) if env_file.exists() else {}
    found = {key: os.environ.get(key) or saved.get(key) or "" for key in URL_KEYS}
    return {key: value for key, value in found.items() if value}


def new_password() -> str:
    """A random password from openssl (Python's own generator if openssl is not installed)."""
    try:
        out = subprocess.run(["openssl", "rand", "-hex", str(PASSWORD_BYTES)],
                             capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return secrets.token_hex(PASSWORD_BYTES)
    return out.stdout.strip()


def new_urls(known: dict[str, str]) -> dict[str, str]:
    """URLs for the missing variables: each its own user and password, on the known host if any."""
    host = make_url(next(iter(known.values()))) if known else URL.create(
        "postgresql+psycopg", host="localhost", port=5432)
    return {key: host.set(username=name, password=new_password(), database=name)
            .render_as_string(hide_password=False)
            for key, name in URL_KEYS.items() if key not in known}


def write_env_urls(env_file: Path) -> None:
    """Puts any missing URL at the top of .env, replacing empty `KEY=` lines."""
    missing = new_urls(current_urls(env_file))
    if not missing:
        return
    old = env_file.read_text().splitlines() if env_file.exists() else []
    kept = [line for line in old if line.strip() not in {f"{k}=" for k in missing}]
    block = ["# Postgres, written by scripts/setup_db.py", *(f"{k}={v}" for k, v in missing.items()), ""]
    env_file.write_text("\n".join(block + kept) + "\n")
    os.environ.update(missing)
    print(f"wrote {', '.join(missing)} to the top of {env_file}")


def role_sql(url: URL) -> str:
    """Creates the URL's user, or gives an existing one the URL's password, and hands it an
    existing database of the URL's name, so the URLs in .env always work."""
    user = (url.username or "").replace('"', '""')
    user_text = (url.username or "").replace("'", "''")
    db = (url.database or "").replace('"', '""')
    db_text = (url.database or "").replace("'", "''")
    password = (url.password or "").replace("'", "''")
    return (
        f"DO $$ BEGIN "
        f"IF EXISTS (SELECT FROM pg_roles WHERE rolname = '{user_text}') THEN "
        f"ALTER ROLE \"{user}\" LOGIN CREATEDB PASSWORD '{password}'; "
        f"ELSE CREATE ROLE \"{user}\" LOGIN CREATEDB PASSWORD '{password}'; END IF; "
        f"IF EXISTS (SELECT FROM pg_database WHERE datname = '{db_text}') THEN "
        f"ALTER DATABASE \"{db}\" OWNER TO \"{user}\"; END IF; END $$;"
    )


def sudo_create_role(url: URL) -> None:
    """Runs role_sql as the postgres system user. Linux only."""
    subprocess.check_call(["sudo", "-u", "postgres", "psql", "-v", "ON_ERROR_STOP=1", "-q", "-c", role_sql(url)])
    print(f"user {url.username} is ready")


def main(argv: list[str] | None = None, ask: Ask = input, env_file: Path = ENV_FILE) -> int:
    args = parse_args(argv)
    write_env_urls(env_file)
    targets = pick_targets(args, current_urls(env_file))
    if args.sudo:
        for target in targets:
            sudo_create_role(target.url)
    try:
        run(targets, args, ask)
    except (OperationalError, ProgrammingError) as exc:
        sys.exit(f"Postgres said: {exc.orig}\nFirst time, or new users? Run again with --sudo (Linux) "
                 "or --admin-url.")
    main_db = next((t for t in targets if t.label == "main"), None)
    return migrate(main_db) if args.migrate and not args.drop and main_db else 0


def run(targets: list[Target], args: argparse.Namespace, ask: Ask) -> None:
    check_test_name(targets)
    for target in targets:
        act(target, args, ask)


if __name__ == "__main__":
    sys.exit(main())
