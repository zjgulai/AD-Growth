#!/bin/sh
# AD-Growth container entrypoint.
# The runtime_data bind mount shadows /app/data at runtime; restore the seed/sample
# CSVs baked into the image whenever they are missing inside the volume so the
# first-boot seed pipeline and sample-download endpoints keep working.
set -e

if [ -d /app/seed_data_baseline ]; then
  for f in /app/seed_data_baseline/*.csv; do
    [ -e "$f" ] || continue
    base="$(basename "$f")"
    if [ ! -f "/app/data/$base" ]; then
      cp "$f" "/app/data/$base" 2>/dev/null || true
    fi
  done
fi

if [ ! -w /app/data ]; then
  echo "[FATAL] /app/data is not writable by the adgrowth user (uid 10001)." >&2
  echo "        On the Docker host run:  mkdir -p runtime_data && chown -R 10001:10001 runtime_data" >&2
  echo "        then restart the container." >&2
  exit 1
fi

exec "$@"
