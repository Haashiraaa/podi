"""Make the API's login secret and write it into .env as JWT_SECRET.

    python -m scripts.setup_jwt            # adds JWT_SECRET at the top of .env if it is missing
    python -m scripts.setup_jwt --rotate   # replaces it; everyone signed in is signed out

The secret comes from `openssl rand -hex 32` (Python's own generator if openssl is missing).
"""

from __future__ import annotations

import argparse
import secrets
import subprocess
from pathlib import Path

from dotenv import dotenv_values

ENV_FILE = Path(".env")
KEY = "JWT_SECRET"
SECRET_BYTES = 32  # 64 hex characters


def new_secret() -> str:
    try:
        out = subprocess.run(["openssl", "rand", "-hex", str(SECRET_BYTES)],
                             capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return secrets.token_hex(SECRET_BYTES)
    return out.stdout.strip()


def current_secret(env_file: Path) -> str:
    saved = dotenv_values(env_file) if env_file.exists() else {}
    return saved.get(KEY) or ""


def is_key_line(line: str) -> bool:
    return line.strip().startswith(f"{KEY}=")


def write_secret(env_file: Path, secret: str) -> None:
    """Puts JWT_SECRET at the top of .env, dropping any older JWT_SECRET line."""
    old = env_file.read_text().splitlines() if env_file.exists() else []
    kept = [line for line in old if not is_key_line(line)]
    block = ["# API login secret, written by scripts/setup_jwt.py", f"{KEY}={secret}", ""]
    env_file.write_text("\n".join(block + kept) + "\n")


def main(argv: list[str] | None = None, env_file: Path = ENV_FILE) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rotate", action="store_true", help="replace an existing secret (signs everyone out)")
    args = parser.parse_args(argv)
    if current_secret(env_file) and not args.rotate:
        print(f"{KEY} is already set in {env_file}; pass --rotate to replace it")
        return 0
    write_secret(env_file, new_secret())
    print(f"wrote {KEY} to the top of {env_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
