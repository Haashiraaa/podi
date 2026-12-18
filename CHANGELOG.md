# Changelog

All notable changes to podi. Entries above the baseline are written automatically by
release-please from commit messages when a release pull request is merged (see
[docs/releasing.md](docs/releasing.md)), so do not edit them by hand.

## [0.10.0](https://github.com/Haashiraaa/podi/compare/podi-v0.9.0...podi-v0.10.0) (2026-12-18)


### Features

* **api:** email verification and password reset over SMTP ([#33](https://github.com/Haashiraaa/podi/issues/33)) ([80b2cdc](https://github.com/Haashiraaa/podi/commit/80b2cdccfb4fdcc9cb6926a25f87fd63f4739c39))

## [0.9.0](https://github.com/Haashiraaa/podi/compare/podi-v0.8.1...podi-v0.9.0) (2026-12-18)


### Features

* haashi error log, atomic writes and one shared logger ([#31](https://github.com/Haashiraaa/podi/issues/31)) ([f01f41f](https://github.com/Haashiraaa/podi/commit/f01f41fd1023d294ce857089ad4a581ef8321902))

## [0.8.1](https://github.com/Haashiraaa/podi/compare/podi-v0.8.0...podi-v0.8.1) (2026-12-17)


### Bug fixes

* **engine:** stop a slow scan at the next candle close and drop stale signals ([#29](https://github.com/Haashiraaa/podi/issues/29)) ([f61e239](https://github.com/Haashiraaa/podi/commit/f61e239e79be3f886d6f691cf1f0d14765fcdfe2))

## [0.8.0](https://github.com/Haashiraaa/podi/compare/podi-v0.7.0...podi-v0.8.0) (2026-12-17)


### Features

* **api:** rate limits on login and sign-up ([#27](https://github.com/Haashiraaa/podi/issues/27)) ([5a0786f](https://github.com/Haashiraaa/podi/commit/5a0786f766745cc91f504a4a7f13d7d5e3783bc5))

## [0.7.0](https://github.com/Haashiraaa/podi/compare/podi-v0.6.0...podi-v0.7.0) (2026-12-17)


### Features

* **api:** setups, encrypted notifier channels and script folders ([#25](https://github.com/Haashiraaa/podi/issues/25)) ([4529a73](https://github.com/Haashiraaa/podi/commit/4529a73f4a92fbdb65df09fc488477142da2ee20))

## [0.6.0](https://github.com/Haashiraaa/podi/compare/podi-v0.5.0...podi-v0.6.0) (2026-12-17)


### Features

* **api:** FastAPI app with sign-up, login, logout and /me ([#23](https://github.com/Haashiraaa/podi/issues/23)) ([233e46a](https://github.com/Haashiraaa/podi/commit/233e46afa367cff6ae3e5c323d5641035f12da4c))

## [0.5.0](https://github.com/Haashiraaa/podi/compare/podi-v0.4.0...podi-v0.5.0) (2026-12-17)


### Features

* scheduler worker with database-backed sent signals; tests always use the test database ([#21](https://github.com/Haashiraaa/podi/issues/21)) ([37239f0](https://github.com/Haashiraaa/podi/commit/37239f0b7e2b29b8eea9038d2cde7170ead2d9ed))

## [0.4.0](https://github.com/Haashiraaa/podi/compare/podi-v0.3.0...podi-v0.4.0) (2026-12-17)


### Features

* **scripts:** separate users and openssl passwords for the main and test databases ([#19](https://github.com/Haashiraaa/podi/issues/19)) ([ee0116b](https://github.com/Haashiraaa/podi/commit/ee0116b7b7e570fe21f286b64c5c2533b5c1ae17))

## [0.3.0](https://github.com/Haashiraaa/podi/compare/podi-v0.2.0...podi-v0.3.0) (2026-12-17)


### Features

* **scripts:** setup_db writes missing database URLs to the top of .env ([#17](https://github.com/Haashiraaa/podi/issues/17)) ([eaba2f2](https://github.com/Haashiraaa/podi/commit/eaba2f2cb5a6934ec328035c77e696125ffd2c2d))

## [0.2.0](https://github.com/Haashiraaa/podi/compare/podi-v0.1.5...podi-v0.2.0) (2026-12-17)


### Features

* **db:** add Postgres models, Alembic migrations and move the scanner CLI to scripts/ ([#15](https://github.com/Haashiraaa/podi/issues/15)) ([8c604ce](https://github.com/Haashiraaa/podi/commit/8c604ced764405e6364db21f62ffdbe09244bf98))

## [0.1.5](https://github.com/Haashiraaa/podi/compare/podi-v0.1.4...podi-v0.1.5) (2026-12-17)


### Refactoring

* replace scanner.py with a small CLI on a scan engine ([#13](https://github.com/Haashiraaa/podi/issues/13)) ([8f6cc06](https://github.com/Haashiraaa/podi/commit/8f6cc065447face624e9ec5d6446352a7c7a7852))

## [0.1.4](https://github.com/Haashiraaa/podi/compare/podi-v0.1.3...podi-v0.1.4) (2026-12-17)


### Refactoring

* **notifiers:** move the MEXC tag and Telegram into plug-ins ([#11](https://github.com/Haashiraaa/podi/issues/11)) ([b441893](https://github.com/Haashiraaa/podi/commit/b4418934971d788e6401b0a1af0a20f51be79209))

## [0.1.3](https://github.com/Haashiraaa/podi/compare/podi-v0.1.2...podi-v0.1.3) (2026-12-17)


### Refactoring

* **sources:** move Binance futures and the volume filter into plug-ins ([#9](https://github.com/Haashiraaa/podi/issues/9)) ([dcf48a4](https://github.com/Haashiraaa/podi/commit/dcf48a41fb8e8aafba162097d4a82fec36a8ecd0))

## [0.1.2](https://github.com/Haashiraaa/podi/compare/podi-v0.1.1...podi-v0.1.2) (2026-12-17)


### Refactoring

* add plug-in base classes and the shared signal format ([#7](https://github.com/Haashiraaa/podi/issues/7)) ([a9199d6](https://github.com/Haashiraaa/podi/commit/a9199d6f43a70ab47a854e3d91c67d71e3523eca))

## [0.1.1](https://github.com/Haashiraaa/podi/compare/podi-v0.1.0...podi-v0.1.1) (2026-12-17)


### Refactoring

* **strategies:** move Momentum v4 into its own module ([#5](https://github.com/Haashiraaa/podi/issues/5)) ([a74f762](https://github.com/Haashiraaa/podi/commit/a74f762e35210474b4fb87c023946d49cda757d3))

## 0.1.0 (2026-12-17)

Baseline.

- The original Momentum Strategy v4 scanner (Binance USDT futures to Telegram) at
  `backend/src/scanner.py`.
- podi installs as a Python package, with offline tests under `tests/backend/`.
