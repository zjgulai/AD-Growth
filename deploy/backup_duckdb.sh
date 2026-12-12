#!/usr/bin/env bash
set -euo pipefail
# AD-Growth DuckDB hot backup (run from the repo deploy dir via crontab).
# Copies the live database + WAL and retains 14 days of snapshots.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
STAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="${BACKUP_DIR:-/opt/ad-growth-backups}"
mkdir -p "${BACKUP_DIR}"
cp -f "${APP_ROOT}/runtime_data/ad_growth.duckdb" "${BACKUP_DIR}/ad_growth_${STAMP}.duckdb"
[ -f "${APP_ROOT}/runtime_data/ad_growth.duckdb.wal" ] && cp -f "${APP_ROOT}/runtime_data/ad_growth.duckdb.wal" "${BACKUP_DIR}/ad_growth_${STAMP}.duckdb.wal"
find "${BACKUP_DIR}" -name "ad_growth_*.duckdb*" -mtime +14 -delete
echo "[OK] Backed up DuckDB snapshot at ${STAMP}"
