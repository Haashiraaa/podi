"""Make the key that encrypts secrets in the database (bot tokens) and write it into .env.

    python -m scripts.setup.encryption_key            # adds ENCRYPTION_KEY if it is missing
    python -m scripts.setup.encryption_key --rotate   # puts a new key first, keeps the old ones

Keep this key safe and backed up: without it, stored bot tokens can't be read and have to be
entered again. --rotate keeps the old keys after the new one, so existing secrets still open.
The random bytes come from `openssl rand`.
"""

from __future__ import annotations

import argparse
import base64
from pathlib import Path

from scripts.setup.env_file import ENV_FILE, new_secret, saved_values, write_at_top

KEY = "ENCRYPTION_KEY"
KEY_BYTES = 32  # what Fernet needs


def new_key() -> str:
    """A Fernet key: 32 random bytes, URL-safe base64."""
    return base64.urlsafe_b64encode(bytes.fromhex(new_secret(KEY_BYTES))).decode()


def main(argv: list[str] | None = None, env_file: Path = ENV_FILE) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rotate", action="store_true", help="add a new key in front of the old ones")
    args = parser.parse_args(argv)
    current = saved_values(env_file).get(KEY, "")
    if current and not args.rotate:
        print(f"{KEY} is already set in {env_file}; pass --rotate to add a new one")
        return 0
    keys = ",".join(k for k in (new_key(), current) if k)
    write_at_top(env_file, "Encrypts bot tokens in the database, written by scripts/setup/encryption_key.py", {KEY: keys})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
