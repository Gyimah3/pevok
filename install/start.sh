#!/bin/sh
# Installs, starts or updates Pevok. Safe to run again: it keeps your data and passwords.
#
#   ./install/start.sh you@example.com     also makes the link for your employer account
set -eu
cd "$(dirname "$0")"

if ! docker compose version > /dev/null 2>&1; then
  echo "Install Docker first: https://docs.docker.com/get-started/get-docker/" >&2
  exit 1
fi
if ! docker info > /dev/null 2>&1; then
  echo "Docker is not running. Open Docker Desktop, wait until it says it is running, then try again." >&2
  exit 1
fi

if [ ! -f .env ]; then
  umask 077
  cat > .env << SETTINGS
# Made by install/start.sh. Keep this file private, and keep a safe copy of it.
PEVOK_DB_PASSWORD=$(openssl rand -hex 24)
# If this changes, everyone must set up their authenticator app again.
PEVOK_SECRET_KEY=$(openssl rand -hex 32)

# Where Pevok opens on this computer.
PEVOK_PORT=8700

# Delete each candidate this many days after their interview. Empty keeps them until you do.
PEVOK_KEEP_DAYS=

# "true" lets anyone who can open this address make an account and practise.
PEVOK_PRACTICE=false

# To invite people elsewhere, fill in both from https://dashboard.ngrok.com and run this again.
# PEVOK_PUBLIC_URL=https://your-name.ngrok-free.app
# NGROK_AUTHTOKEN=
SETTINGS
  echo "Made install/.env with new passwords."
fi

setting() { sed -n "s/^$1=//p" .env | tail -1; }
url=$(setting PEVOK_PUBLIC_URL)

set -- "${1:-}"
if [ -n "$(setting NGROK_AUTHTOKEN)" ]; then
  case $url in
    https://*) ;;
    *) echo "To share, PEVOK_PUBLIC_URL in install/.env must be your https:// ngrok address." >&2; exit 1 ;;
  esac
  export COMPOSE_PROFILES=share
  echo "Sharing is on. Everything candidates send passes through ngrok."
else
  # Docker leaves it running when sharing is turned off, so stop it here.
  docker compose --profile share rm --stop --force ngrok
  url=
fi
export PEVOK_PUBLIC_URL="$url"

docker compose up --detach --build --wait --remove-orphans
echo "Pevok is running: ${url:-http://127.0.0.1:$(setting PEVOK_PORT)}/hire"
if [ -n "$1" ]; then
  docker compose exec -T app pevok add-employer "$1"
fi
