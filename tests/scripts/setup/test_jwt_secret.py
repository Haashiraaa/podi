"""scripts/setup/jwt_secret.py writes a fresh secret into .env, and keeps an existing one unless told."""

from __future__ import annotations

from pathlib import Path

from scripts.setup import jwt_secret as setup_jwt


def secret_lines(env: Path) -> list[str]:
    return [line for line in env.read_text().splitlines() if line.startswith("JWT_SECRET=")]


def test_a_missing_secret_is_written_at_the_top(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("TELEGRAM_CHAT_ID=1\nJWT_SECRET=\n")
    setup_jwt.main([], env_file=env)
    lines = env.read_text().splitlines()
    assert lines[0].startswith("# API login secret") and lines[-1] == "TELEGRAM_CHAT_ID=1"
    secret = lines[1].removeprefix("JWT_SECRET=")
    assert len(secret) == 64 and int(secret, 16) >= 0
    assert len(secret_lines(env)) == 1


def test_works_without_an_env_file(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    setup_jwt.main([], env_file=env)
    assert len(secret_lines(env)) == 1


def test_an_existing_secret_is_kept_unless_rotated(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("JWT_SECRET=keep-me\n")
    setup_jwt.main([], env_file=env)
    assert secret_lines(env) == ["JWT_SECRET=keep-me"]
    setup_jwt.main(["--rotate"], env_file=env)
    assert len(secret_lines(env)) == 1 and secret_lines(env) != ["JWT_SECRET=keep-me"]
