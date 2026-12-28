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
