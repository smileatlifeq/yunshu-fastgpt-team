#!/usr/bin/env bash
set -euo pipefail
# Keep the same replica key across restarts; this volume belongs to this Compose project.
key=/data/db/.yunshu-replica-key
if [ ! -s "$key" ]; then
  umask 077
  openssl rand -base64 512 > "$key"
fi
chmod 400 "$key"
chown 999:999 "$key"
exec docker-entrypoint.sh mongod --auth --bind_ip_all --keyFile "$key" --replSet rs0 --wiredTigerCacheSizeGB 0.25
