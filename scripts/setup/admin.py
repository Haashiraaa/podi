"""Make an account an admin, or take admin away. The account must already exist: sign up first.

    python -m scripts.setup.admin you@example.com            # makes it an admin
    python -m scripts.setup.admin you@example.com --remove   # back to a normal account

Uses DATABASE_URL from .env. Admins have no setup or channel limits and can use /api/admin.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable

from sqlalchemy.orm import Session

from backend.src.db import queries
from backend.src.db.session import create_session


def main(argv: list[str] | None = None, sessions: Callable[[], Session] = create_session) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("email", help="the account's email address")
    parser.add_argument("--remove", action="store_true", help="take admin away instead")
    args = parser.parse_args(argv)
    with sessions() as db:
        user = queries.user_by_email(db, args.email)
        if user is None:
            print(f"No account with {args.email}. Sign up first, then run this again.")
            return 1
        user.is_admin = not args.remove
        db.commit()
    print(f"{args.email} is {'no longer' if args.remove else 'now'} an admin")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
