#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
work=$(mktemp -d "$PWD/.connect.XXXXXX")
trap 'rm -f "$work/ai.env"; rmdir "$work"' EXIT
if [ -f ai.env ]; then cp ai.env "$work/ai.env"; fi
docker compose run --rm --user "$(id -u):$(id -g)" \
    -v "$work:/settings" -e PEVOK_CONNECT_FILE=/settings/ai.env app pevok connect
if [ -f "$work/ai.env" ]; then
    chmod 600 "$work/ai.env"
    mv "$work/ai.env" ai.env
    echo 'Run ./install/start.sh to apply server settings.'
fi
