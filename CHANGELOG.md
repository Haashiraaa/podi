# Changelog

All notable changes to podi. Entries above the baseline are written automatically by
release-please from commit messages when a release pull request is merged (see
[docs/releasing.md](docs/releasing.md)), so do not edit them by hand.

## [0.1.1](https://github.com/Haashiraaa/podi/compare/podi-v0.1.0...podi-v0.1.1) (2026-12-17)


### Refactoring

* **strategies:** move Momentum v4 into its own module ([#5](https://github.com/Haashiraaa/podi/issues/5)) ([a74f762](https://github.com/Haashiraaa/podi/commit/a74f762e35210474b4fb87c023946d49cda757d3))

## 0.1.0 (2026-12-17)

Baseline.

- The original Momentum Strategy v4 scanner (Binance USDT futures to Telegram) at
  `backend/src/scanner.py`.
- podi installs as a Python package, with offline tests under `tests/backend/`.
