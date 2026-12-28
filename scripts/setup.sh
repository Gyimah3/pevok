#!/bin/sh
# Prepares this folder for work. Safe to run again: it never replaces your .env file.
set -eu
cd "$(dirname "$0")/.."
uv sync --all-extras
npm --prefix web ci --no-fund --no-audit
main=$(git worktree list --porcelain | sed -n '1s/^worktree //p')
if [ ! -f .env ] && [ -f "$main/.env" ]; then
  # Work trees share one database, so they must share its password.
  cp -p "$main/.env" .env
  echo "Copied .env from $main."
elif [ ! -f .env ]; then
  password=$(openssl rand -hex 24)
  umask 077
  sed "s/CHANGE_ME/$password/g" .env.example > .env
  echo "Made .env with a new database password."
fi
if ! grep -q '^PEVOK_SECRET_KEY=' .env; then
  printf '\n# Sign-in depends on this. If it changes, every authenticator app must be set up again.\nPEVOK_SECRET_KEY=%s\n' "$(openssl rand -hex 32)" >> .env
  echo "Added a new secret key to .env."
fi
