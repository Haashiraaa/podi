#!/usr/bin/env bash
# Decides which CI jobs a push needs, so the backend checks only run when something they
# check changed.
#
# Writes backend=true|false to $GITHUB_OUTPUT (or stdout when run by hand), with the reason in
# the log.
#
#   backend   runs when the push changes backend/, scripts/, tests/, alembic/, alembic.ini or pyproject.toml, unless
#             the pull request (or, before one is open, the head commit) is titled `docs: ...` /
#             `docs(scope): ...`. A docs change never needs the tests.
#   always    runs on "Run workflow" by hand, when CI itself changes (ci.yml or this script),
#             and whenever the changed files cannot be worked out, so a doubt never skips a check.
#
# What counts as "the push": on main, the commits since the previous push (before..sha); on any
# other branch, everything the branch adds to main (merge-base..sha). The whole branch, not just
# the latest push, so a later docs-only push cannot skip backend changes made earlier.
#
# When a frontend/ folder is added, give it its own output here and its own job in ci.yml.
#
# Inputs (from the workflow): EVENT, REF, SHA, BEFORE, REPO, HEAD_MSG, and GH_TOKEN for the
# pull request lookup.
set -uo pipefail

out() { if [[ -n "${GITHUB_OUTPUT:-}" ]]; then echo "$1" >> "$GITHUB_OUTPUT"; else echo "$1"; fi; }
all() { echo "$1"; out backend=true; exit 0; }

[[ "${EVENT:-}" == "workflow_dispatch" ]] && all "Started by hand: running everything."

ZERO=0000000000000000000000000000000000000000
if [[ "${REF:-}" == "refs/heads/main" ]]; then
  BASE="${BEFORE:-}"
  if [[ -z "$BASE" || "$BASE" == "$ZERO" ]] || ! git cat-file -e "$BASE^{commit}" 2>/dev/null; then
    all "No previous commit to compare with on main: running everything."
  fi
else
  BASE=$(git merge-base origin/main "$SHA" 2>/dev/null) || all "No merge base with main: running everything."
fi

FILES=$(git diff --name-only "$BASE" "$SHA" 2>/dev/null) || all "Could not list the changed files: running everything."
echo "Changed since ${BASE:0:7}:"
while IFS= read -r f; do echo "  ${f:-(nothing)}"; done <<<"$FILES"

if grep -qE '^(\.github/workflows/ci\.yml|\.github/scripts/ci_changes\.sh)$' <<<"$FILES"; then
  all "CI itself changed: running everything."
fi

# The title that decides "docs": the branch's open pull request, else the head commit's subject.
# On main a squash merge's subject is the pull request's title, so the head commit is enough.
TITLE=""
if [[ "${REF:-}" != "refs/heads/main" && -n "${REPO:-}" ]]; then
  TITLE=$(gh api "repos/$REPO/commits/$SHA/pulls" --jq '[.[] | select(.state == "open")][0].title // ""' 2>/dev/null || true)
fi
[[ -z "$TITLE" ]] && TITLE=$(head -n1 <<<"${HEAD_MSG:-}")
echo "Title: ${TITLE:-(none)}"

if grep -qE '^(backend|scripts|tests|alembic)/|^(pyproject\.toml|alembic\.ini)$' <<<"$FILES"; then
  if grep -qE '^docs(\([^)]*\))?!?:' <<<"$TITLE"; then
    echo "backend: skipped, the title is docs."
    out backend=false
  else
    echo "backend: runs, backend files changed."
    out backend=true
  fi
else
  echo "backend: skipped, no backend files changed."
  out backend=false
fi
