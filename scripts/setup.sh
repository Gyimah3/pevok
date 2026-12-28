#!/bin/sh
# Prepares this folder for work. Safe to run again: it never replaces your .env file.
set -eu
cd "$(dirname "$0")/.."
uv sync --all-extras
if [ ! -f .env ]; then
  password=$(openssl rand -hex 24)
  umask 077
  sed "s/CHANGE_ME/$password/g" .env.example > .env
  echo "Made .env with a new database password."
fi
