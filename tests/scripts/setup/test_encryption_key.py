"""scripts/setup/encryption_key.py writes a Fernet key, and --rotate puts a new one first."""

from __future__ import annotations

from pathlib import Path

from cryptography.fernet import Fernet

from scripts.setup import encryption_key


def saved_keys(env: Path) -> list[str]:
    [line] = [line for line in env.read_text().splitlines() if line.startswith("ENCRYPTION_KEY=")]
    return line.removeprefix("ENCRYPTION_KEY=").split(",")


def test_writes_a_working_key(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    encryption_key.main([], env_file=env)
    [key] = saved_keys(env)
    fernet = Fernet(key.encode())
    assert fernet.decrypt(fernet.encrypt(b"hi")) == b"hi"


def test_keeps_the_key_unless_rotated_and_rotation_keeps_old_keys(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    encryption_key.main([], env_file=env)
    [first] = saved_keys(env)
    encryption_key.main([], env_file=env)
    assert saved_keys(env) == [first]
    encryption_key.main(["--rotate"], env_file=env)
    new, old = saved_keys(env)
    assert old == first and new != first
