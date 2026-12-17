# podi

A crypto signal scanner that is being turned into a backend service with plug-ins:
strategies, data sources, coin filters, enrichers and alert channels.

Today it holds the original Momentum Strategy v4 scanner (Binance USDT futures to Telegram)
at `backend/src/scanner.py`, unchanged. The plan is to split it into modules under
`backend/src/` step by step, with tests proving the signals stay identical.

## Setup

Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env             # then fill in your Telegram token and chat id
```

## Run the current scanner

The scanner reads its settings from environment variables (see `.env.example`).

```bash
python backend/src/scanner.py --list-universe            # which coins pass the filters
python backend/src/scanner.py --check SOLUSDT            # recent signals for one coin
python backend/src/scanner.py --once --dry-run --top 50  # one scan, print instead of sending
python backend/src/scanner.py                            # run forever, sends to Telegram
```

Binance refuses connections from some countries. If you see an HTTP 451 error, the scanner
needs to run from a server in another country.

## Tests

```bash
pytest
```

The tests run offline on generated candles; they need no internet or Binance access.

## CI and releases

Every push runs CI (`.github/workflows/ci.yml`): ruff, pyright and the tests, only when backend
code changed. `ci-ok` is the one check to require on `main`. Pull requests are squash-merged with a
Conventional Commits title (`feat: ...`, `fix: ...`, `chore: ...`), and release-please turns those
into the changelog, version and tags. See [docs/releasing.md](docs/releasing.md).

## Layout

```
backend/
  src/
    scanner.py   original scanner, kept as the reference until the refactor is done
                 the plug-in modules (strategies/, sources/, notifiers/ ...) go here,
                 imported as backend.src.<module>
tests/
  backend/       offline tests, laid out like the plug-ins
    strategies/momentum_v4/
    sources/binance_futures/
    filters/
    enrichers/
    notifiers/telegram/
```

Backend tests mirror the plug-in folders: a test for `backend/src/notifiers/discord.py` goes in
`tests/backend/notifiers/discord/`. Shared candle fixtures are in `tests/conftest.py`. Scripts in `scripts/` are tested in `tests/scripts/`.
Frontend tests will go in `tests/frontend/`.
