# podi

A crypto signal scanner that is being turned into a backend service with plug-ins:
strategies, data sources, coin filters, enrichers and alert channels.

Today it runs the Momentum Strategy v4 scanner (Binance USDT futures to Telegram), built from
plug-ins under `backend/src/`. Recorded real candles prove the signals match the original script.

## Setup

Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env             # then fill in your Telegram token and chat id
```

## Run the scanner

The scanner reads its settings from environment variables (see `.env.example`).

```bash
python -m scripts.scanner --list-universe            # which coins pass the filters
python -m scripts.scanner --check SOLUSDT            # recent signals for one coin
python -m scripts.scanner --once --dry-run --top 50  # one scan, print instead of sending
python -m scripts.scanner                            # run forever, sends to Telegram
```

Binance refuses connections from some countries. If you see an HTTP 451 error, the scanner
needs to run from a server in another country.

## Database

Postgres 16 with SQLAlchemy models (`backend/src/db/orm/tables.py`) and Alembic migrations
(`alembic/versions/`). The scanner command does not need it yet.

Install Postgres on your machine (Arch: `yay -S postgresql`, then
`sudo -u postgres initdb -D /var/lib/postgres/data` and `sudo systemctl enable --now postgresql`),
then:

```bash
python -m scripts.setup.database --sudo --migrate   # first time: URLs into .env, user, databases, tables
python -m scripts.setup.database --reset --test     # fresh test database
python -m scripts.setup.database --drop --main      # asks you to type the name first
alembic revision --autogenerate -m "what changed"   # after editing tables.py
```

When `DATABASE_URL` or `TEST_DATABASE_URL` is missing, the script writes it at the top of `.env`
(users `podi` and `podi_test`, each with its own password from `openssl rand`). `--sudo` creates
both users through `sudo -u postgres psql`.
`--main` or `--test` picks one database (both when neither is given); `--drop` drops,
`--reset` drops and creates, and with no action flag it creates. Without sudo, `--admin-url`
connects as an admin instead. See `python -m scripts.setup.database --help`.

With Docker, `docker compose up -d` starts the same Postgres instead (see `compose.yaml`).

## API

```bash
python -m backend.src.main --reload   # http://127.0.0.1:8000/docs lists every route
```

It needs `JWT_SECRET` in `.env`: `python -m scripts.setup.jwt_secret` writes one (from `openssl rand`)
at the top of `.env`, and `--rotate` replaces it, which signs everyone out. Accounts live under
`/api/auth`: `register`, `login`, `logout` and `me`. `/api/setups` lists, creates, edits
(`PATCH`) and deletes your own scan setups, `/api/setups/{id}/signals` lists what one found, and
`/api/plugins` lists every plug-in with the settings it takes. Bot tokens never go in a setup:
`/api/channels` stores notifier channels (for example a Telegram bot and chat), with secrets
encrypted, and a setup sends to one through its `channel_id`. `POST /api/channels/{id}/test`
sends a test message. Encryption needs `ENCRYPTION_KEY`: `python -m scripts.setup.encryption_key`
writes it to `.env` (back it up: without it, stored tokens can't be read), and `--rotate` adds a
new key in front of the old ones. The web app signs in with an HttpOnly
cookie and sends `X-Podi-Client: web` on every request; scripts send
`Authorization: Bearer <token>` instead.

Login and sign-up are rate limited (`backend/src/api/limits.py`): 30 logins per address per
10 minutes, 5 wrong passwords per address and account per 10 minutes, 5 sign-ups per address
per hour. Past a limit the API answers 429 with `Retry-After`.

With the API running, `python -m scripts.test.api` checks it end to end (health, sign-up,
setups, plug-ins, log out). Add `--email` and `--password` to use your own account.

## Logs and errors

Every module logs through one shared logger, as in Kairon: `from backend.src.logger import logger`
(haashi's `Logger`, f-string messages, `time [LEVEL] podi: message` on stderr; `LOG_LEVEL` and
`LOG_JSON` in `.env`). `report_error(message, exc,
context)` also saves the error with its traceback to `logs/errors_log.jsonl` (set
`ERROR_LOG_DIR` to move it): failed scans, setups that can't be built and unhandled API errors
land there. Files podi writes itself (`.env`, sent signals, recorded candles) are written
atomically with haashi's `FileHandler`, so a crash never leaves half a file.

## Tests

```bash
pytest
```

The tests need no internet or Binance access. The database tests run when `TEST_DATABASE_URL`
is set (CI always sets it) and are skipped otherwise.

## CI and releases

Every push runs CI (`.github/workflows/ci.yml`): ruff, pyright and the tests, only when backend
code changed. `ci-ok` is the one check to require on `main`. Pull requests are squash-merged with a
Conventional Commits title (`feat: ...`, `fix: ...`, `chore: ...`), and release-please turns those
into the changelog, version and tags. See [docs/releasing.md](docs/releasing.md).

## Layout

```
backend/
  src/
    engine/      one scan pass: candles, sent-signal memory, delivery
    plugins.py   the base every plug-in builds on (registry by name, settings)
    strategies/  momentum_v4/          sources/   binance_futures/
    filters/     volume.py             enrichers/ mexc.py
    notifiers/   telegram.py, console.py, channels.py (stored channels, secrets encrypted)
    exceptions/  errors.py: every custom error
    config/      server settings (settings.py)
    db/          orm/ (base.py, tables.py), session.py, queries.py
    workers/     scheduler.py: runs every enabled setup when its candle closes
    api/         routes/ (auth, setups, channels, plugins), plugin_configs.py, deps.py, session.py, schemas.py (API models)
    security/    passwords.py (argon2), tokens.py (JWT), crypto.py (Fernet), ratelimit.py
    main.py      the FastAPI app
    logger.py    the shared logger and the error log (haashi)
    schemas.py   shared models, settings and enums
                 everything is imported as backend.src.<module>
scripts/
  scanner.py, add_setup.py, save_fixtures.py
  setup/         sets things up: database.py (databases, URLs in .env), jwt_secret.py,
                 encryption_key.py
  test/          checks a running podi: api.py
tests/
  backend/       offline tests, laid out like the plug-ins
    engine/
    exceptions/
    strategies/momentum_v4/
    sources/binance_futures/
    filters/
    enrichers/
    notifiers/telegram/
```

Backend tests mirror the plug-in folders: a test for `backend/src/notifiers/discord.py` goes in
`tests/backend/notifiers/discord/`. Shared candle fixtures are in `tests/conftest.py`. Scripts in `scripts/` are tested in `tests/scripts/`, in the same folders
(`scripts/setup/database.py` in `tests/scripts/setup/`).
Frontend tests will go in `tests/frontend/`.
