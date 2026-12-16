#!/usr/bin/env bash
set -euo pipefail
# AD-Growth DuckDB hot backup (run from the repo deploy dir via crontab).
# Copies every physical workspace slot (na_main / eu_main / sandbox) + WAL, retains 14 days.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
STAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="${BACKUP_DIR:-/opt/ad-growth-backups}"
mkdir -p "${BACKUP_DIR}"
shopt -s nullglob
DBS=("${APP_ROOT}"/runtime_data/ad_growth*.duckdb)
if [ "${#DBS[@]}" -eq 0 ]; then
  echo "[FAIL] No DuckDB files matched ${APP_ROOT}/runtime_data/ad_growth*.duckdb" >&2
  exit 1
fi
for DB in "${DBS[@]}"; do
  BASE=$(basename "${DB}" .duckdb)
  cp -f "${DB}" "${BACKUP_DIR}/${BASE}_${STAMP}.duckdb"
  if [ -f "${DB}.wal" ]; then
    cp -f "${DB}.wal" "${BACKUP_DIR}/${BASE}_${STAMP}.duckdb.wal"
  fi
done
find "${BACKUP_DIR}" -name "ad_growth*.duckdb*" -mtime +14 -delete
echo "[OK] Backed up ${#DBS[@]} DuckDB slot snapshot(s) at ${STAMP}"
