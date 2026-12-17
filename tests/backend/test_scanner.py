"""The command line: settings from the environment, and its printouts."""

from __future__ import annotations

import pytest

from backend.src import scanner as cli
from backend.src.engine import Scanner
from tests.backend.engine.fakes import RECORDED, config, plugins


def test_env_and_flags_become_a_scan_setup() -> None:
    env = {"TIMEFRAME": "15m", "MIN_VOLUME": "5000000", "TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"}
    config = cli.config_from_env(env, cli.parse_args(["--top", "20"]))
    assert config.timeframe == "15m"
    assert config.coin_filter.settings == {"min_quote_volume": "5000000", "top_n": 20}
    assert config.notifier.name == "telegram"
    assert not cli.needs_telegram(config)


def test_dry_run_prints_and_needs_no_telegram() -> None:
    config = cli.config_from_env({}, cli.parse_args(["--dry-run"]))
    assert config.notifier.name == "console"
    assert not cli.needs_telegram(config)
    assert cli.needs_telegram(cli.config_from_env({}, cli.parse_args([])))


def test_bad_timeframe_stops_with_a_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TIMEFRAME", "4h")
    with pytest.raises(SystemExit, match="Bad setting"):
        cli.main(["--dry-run", "--once"])


@pytest.mark.skipif(not RECORDED.exists(), reason="no recorded candles")
def test_check_prints_signals_and_state(capsys: pytest.CaptureFixture[str]) -> None:
    cli.run_check(Scanner(config(), plugins()), "SOLUSDT", bars=30)
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "SOLUSDT 30m: signals in the last 30 candles (times are UTC)"
    assert any("SHORT  entry 54.46" in line and "[Trend (4H DOWN, 1H DOWN)]" in line for line in out)
    assert any(line.startswith("Now: regime DOWN") for line in out)


def test_list_universe_counts(capsys: pytest.CaptureFixture[str]) -> None:
    cli.list_universe(Scanner(config(), plugins()))
    out = capsys.readouterr().out
    assert "USDT perpetuals trading on Binance futures: 3 (3 listed at least 20 days)" in out
    assert "top_n 400): 2 coins" in out
    assert "Biggest 15: ETHUSDT, SOLUSDT" in out
