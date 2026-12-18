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

### Limits and admins

Each person may have 3 setups and 3 channels (`DEFAULT_MAX_SETUPS`, `DEFAULT_MAX_CHANNELS` in
`.env`); past that, creating one answers 403. `GET /api/auth/limits` shows what you use and your
limit. Admins have no limits. Make your own account an admin after signing up:

```bash
python -m scripts.setup.admin you@example.com            # --remove takes it away
```

Admins get `/api/admin/users` (every account with its usage) and `PATCH /api/admin/users/{id}`
with `max_setups`, `max_channels` (null goes back to the default), `is_active` and `is_admin`.
A lower limit keeps what the person already has; they just can't add more. A switched-off
account can't sign in and its setups stop running. Admins can't switch off or demote themselves.

### Email: confirm your address, reset your password

podi sends these itself over SMTP (`backend/src/mail/`), like Kairon, so any provider with SMTP
details works. Fill in the `MAIL_*` lines and `APP_BASE_URL` in `.env`; while any is empty, email
is off and the rest of the API works as before. For local testing a Gmail account is enough:
turn on 2-step verification, make an app password at https://myaccount.google.com/apppasswords,
then

```
MAIL_SMTP_HOST=smtp.gmail.com
MAIL_SMTP_PORT=465
MAIL_SMTP_USER=you@gmail.com
MAIL_SMTP_PASSWORD=the-16-letter-app-password
MAIL_FROM=podi <you@gmail.com>
APP_BASE_URL=http://localhost:5173
```

Sign-up emails a confirmation link (48 hours). The routes, all under `/api/auth`:

- `POST forgot-password {email}`: emails a reset link (1 hour, works once). Always answers 202
  with the same text, so nobody can learn which addresses have an account.
- `POST reset-password {token, new_password}`: sets the password and signs out every earlier
  login. A reset also confirms the address.
- `POST verify-email {token}`: confirms the address. No login needed.
- `POST send-verification`: signed in, sends a fresh confirmation link (503 when email is off).

Links look like `APP_BASE_URL/reset-password#token=...` and `/verify-email#token=...`; the web app
reads the token after `#` and posts it. Only a hash of each token is stored. `/api/auth/me` has
`email_verified`. Limits: 5 reset requests per address and 3 per inbox per hour, 10 bad links per
address per 15 minutes, 1 confirmation email a minute and 5 an hour per account.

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
    api/         routes/ (auth, recovery, setups, channels, plugins, admin), quotas.py, plugin_configs.py, deps.py, session.py, schemas.py (API models)
    security/    passwords.py (argon2), tokens.py (JWT), crypto.py (Fernet), ratelimit.py,
                 mail_tokens.py (one-time links)
    mail/        sender.py (SMTP), account.py (confirm and reset emails)
    main.py      the FastAPI app
    logger.py    the shared logger and the error log (haashi)
    schemas.py   shared models, settings and enums
                 everything is imported as backend.src.<module>
scripts/
  scanner.py, add_setup.py, save_fixtures.py
  setup/         sets things up: database.py (databases, URLs in .env), jwt_secret.py,
                 encryption_key.py, admin.py (make an account an admin)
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
