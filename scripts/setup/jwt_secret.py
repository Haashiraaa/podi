"""Make the API's login secret and write it into .env as JWT_SECRET.

    python -m scripts.setup.jwt_secret            # adds JWT_SECRET at the top of .env if missing
    python -m scripts.setup.jwt_secret --rotate   # replaces it; everyone signed in is signed out

The secret comes from `openssl rand -hex 32`.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from scripts.setup.env_file import ENV_FILE, new_secret, saved_values, write_at_top

KEY = "JWT_SECRET"
SECRET_BYTES = 32  # 64 hex characters


def main(argv: list[str] | None = None, env_file: Path = ENV_FILE) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rotate", action="store_true", help="replace an existing secret (signs everyone out)")
    args = parser.parse_args(argv)
    if KEY in saved_values(env_file) and not args.rotate:
        print(f"{KEY} is already set in {env_file}; pass --rotate to replace it")
        return 0
    write_at_top(env_file, "API login secret, written by scripts/setup/jwt_secret.py", {KEY: new_secret(SECRET_BYTES)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
