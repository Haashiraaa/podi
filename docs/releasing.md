# Releasing

Changelog, version numbers and tags are automated, the same way as in Kairon. You never edit
`CHANGELOG.md`, bump a version or run `git tag` by hand. What drives it all is the **commit
message** (in practice the pull request title, since pull requests are squash-merged).

## How it works

Releases happen **only from `main`**.

1. Work is merged into `main` with a squash merge. The pull request title follows
   [Conventional Commits](https://www.conventionalcommits.org/): `feat: ...`, `fix: ...`,
   `chore: ...`. That title becomes the commit message on `main`.
2. On every push to `main`, the **Release** workflow (`.github/workflows/release.yml`) runs
   [release-please](https://github.com/googleapis/release-please). It reads the commits since
   the last release and keeps one pull request open, titled `chore(main): release X.Y.Z`.
3. That pull request only holds the new `CHANGELOG.md` section and the version bump
   (`pyproject.toml`, `.release-please-manifest.json`).
4. **A person merges that pull request when they want to ship.** Merging creates the tag
   `vX.Y.Z` and a GitHub Release with the same notes. Until then nothing is tagged.
5. The server deploys a tag, not a branch tip.

## What each commit type does

| Commit type | Appears in changelog | Version effect (before 1.0) |
|---|---|---|
| `feat:` | Features | minor bump (0.1.0 → 0.2.0) |
| `fix:`, `perf:` | Bug fixes, Performance | patch bump (0.1.0 → 0.1.1) |
| `refactor:`, `docs:` | Refactoring, Documentation | no release on their own |
| `test:`, `chore:`, `ci:`, `build:`, `style:` | hidden | no release on their own |
| `feat!:` or a `BREAKING CHANGE:` footer | Features, flagged | minor bump before 1.0, major after |

A scope is optional: `feat(notifiers): add Discord`. The **Commit messages (advisory)** CI job
warns about any commit on a branch that is not in this form. It never fails the build.

## One-time setup (in GitHub, not in code)

1. **Allow Actions to open pull requests:** Settings → Actions → General → Workflow permissions →
   tick "Allow GitHub Actions to create and approve pull requests".
2. **Create the token** `RELEASE_PLEASE_TOKEN`: a fine-grained personal access token for this
   repository only, with *Contents: read and write* and *Pull requests: read and write*. Save it
   as a repository secret with that exact name. Pull requests opened by the default token do not
   trigger CI, so without it the required `ci-ok` check never runs on the release pull request.
3. **Protect `main`:** Settings → Rules → Rulesets (or Branches) → target `main`: require a pull
   request, require the status check **`ci-ok`**, and block force pushes and deletion. Private
   repositories on GitHub's Free plan may not enforce this; then rely on deploying tags only.

## First release

`release-please-config.json` has a `bootstrap-sha`, the commit from which history is counted, and
`.release-please-manifest.json` says the current version is `0.1.0`, matching the baseline
section in `CHANGELOG.md`. The first release pull request will propose `0.2.0` if a `feat:` has
been merged since, or `0.1.1` for a `fix:`.

## CI and releases

CI (`.github/workflows/ci.yml`) does not run on the release pull request or the release commit:
they only change version numbers and the changelog, and the code was already tested on its own
branch and on `main`. So check that `main` is green before merging a release pull request.

## If something goes wrong

- **The release pull request has a wrong version:** edit its branch, or set `"release-as"` in
  `release-please-config.json` in a commit with a visible type, then remove it after the release.
- **A pull request was squash-merged with a non-conventional title:** edit the merged pull
  request's description, add the block below, then merge anything small into `main` so
  release-please runs again:

  ```
  BEGIN_COMMIT_OVERRIDE
  feat(notifiers): add Discord alerts
  END_COMMIT_OVERRIDE
  ```
- **The Release workflow fails with a permissions error:** setup step 1 or 2 was missed.
