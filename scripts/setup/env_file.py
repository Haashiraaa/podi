"""Shared by the setup scripts: random secrets, and writing variables at the top of .env."""

from __future__ import annotations

import os
import secrets
import subprocess
from pathlib import Path

from dotenv import dotenv_values
from haashi.utility import FileHandler

ENV_FILE = Path(".env")


def new_secret(n_bytes: int) -> str:
    """Random hex from `openssl rand` (Python's own generator if openssl is not installed)."""
    try:
        out = subprocess.run(["openssl", "rand", "-hex", str(n_bytes)],
                             capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return secrets.token_hex(n_bytes)
    return out.stdout.strip()


def saved_values(env_file: Path) -> dict[str, str]:
    """The variables set in .env (empty ones left out)."""
    saved = dotenv_values(env_file) if env_file.exists() else {}
    return {key: value for key, value in saved.items() if value}


def write_at_top(env_file: Path, title: str, values: dict[str, str]) -> None:
    """Puts the variables at the top of .env under a comment, dropping older lines for them,
    and sets them in this process too."""
    old = env_file.read_text().splitlines() if env_file.exists() else []
    kept = [line for line in old if line.split("=", 1)[0].strip() not in values]
    block = [f"# {title}", *(f"{key}={value}" for key, value in values.items()), ""]
    # atomic (haashi): a crash mid-write keeps the old .env, passwords and keys intact
    FileHandler().save_txt("\n".join(block + kept) + "\n", env_file)
    os.environ.update(values)
    print(f"wrote {', '.join(values)} to the top of {env_file}")
