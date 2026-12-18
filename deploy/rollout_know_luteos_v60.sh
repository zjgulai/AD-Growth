#!/usr/bin/env bash
# AD-Growth v6.0.0 GA immutable-SHA isolated rollout & $0 contract verifier for https://know.luteos.com.
# Reuses deploy/docker-compose.isolated.yml + deploy/rollout_isolated.py isolation guarantees:
# dedicated ad-growth-* Compose project, private gateway bind, UID 10001 runtime_data, cold multi-slot
# DuckDB + Vault backup, automatic rollback on failure, and post-boot sandbox 68-tool/4-category/3-payer verification.
set -euo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${APP_ROOT}"

EXPECTED_VERSION="6.0.0"
EXPECTED_SHA="${ADG_RELEASE_SHA:-}"
if [[ ! "${EXPECTED_SHA}" =~ ^[a-f0-9]{40}$ ]]; then
  printf '%s\n' "[FAIL] 必须通过环境变量提供完整 40 位小写十六进制 ADG_RELEASE_SHA" >&2
  exit 2
fi

NO_FETCH=false
for arg in "$@"; do
  case "${arg}" in
    --no-fetch) NO_FETCH=true ;;
    *)
      printf '%s\n' "[FAIL] 不支持的参数: ${arg}（仅支持 --no-fetch 离线 bundle 模式）" >&2
      exit 2
      ;;
  esac
done

COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-ad-growth-know}"
COMPOSE_FILE="${COMPOSE_FILE:-${APP_ROOT}/deploy/docker-compose.isolated.yml}"
ENV_FILE="${ENV_FILE:-/opt/ad-growth-know/shared/env.prod}"
ADG_DATA_DIR="${ADG_DATA_DIR:-/opt/ad-growth-know/shared/runtime_data}"
ADG_BACKUP_DIR="${ADG_BACKUP_DIR:-/opt/ad-growth-know-backups}"
ADG_BIND_ADDR="${ADG_BIND_ADDR:-172.20.0.1}"
ADG_BIND_PORT="${ADG_BIND_PORT:-18100}"
ADG_IMAGE="${ADG_IMAGE:-momcozy-ad-growth:6.0.0}"
PUBLIC_ORIGIN_EXPECTED="${PUBLIC_ORIGIN_EXPECTED:-}"

if [[ ! "${COMPOSE_PROJECT_NAME}" =~ ^ad-growth-[a-z0-9][a-z0-9-]{0,40}$ ]]; then
  printf '%s\n' "[FAIL] COMPOSE_PROJECT_NAME 必须为独立 ad-growth-* 项目名，严禁覆盖其他网关服务: ${COMPOSE_PROJECT_NAME}" >&2
  exit 1
fi

if [[ -n "$(git status --porcelain --untracked-files=no --ignore-submodules=all)" ]]; then
  printf '%s\n' "[FAIL] 仓库跟踪文件存在未提交改动，拒绝发布" >&2
  exit 1
fi

shopt -s nullglob
STRAY_DEV_DBS=("${APP_ROOT}"/data/*.duckdb "${APP_ROOT}"/data/*.duckdb.wal)
if [[ "${#STRAY_DEV_DBS[@]}" -gt 0 ]]; then
  printf '%s\n' "[FAIL] 检测到源码目录 data/ 下混入开发机 .duckdb 文件，硬阻断以防覆盖生产状态" >&2
  exit 1
fi

if [[ "${NO_FETCH}" == "false" ]]; then
  if [[ "$(git branch --show-current)" != "main" ]]; then
    printf '%s\n' "[FAIL] 在线拉取模式仅允许在 main 分支执行" >&2
    exit 1
  fi
  git fetch origin main
  git merge --ff-only refs/remotes/origin/main
fi

CURRENT_SHA="$(git rev-parse HEAD)"
if [[ "${CURRENT_SHA}" != "${EXPECTED_SHA}" ]]; then
  printf '%s\n' "[FAIL] 本机 HEAD (${CURRENT_SHA}) 与 ADG_RELEASE_SHA (${EXPECTED_SHA}) 不一致" >&2
  exit 1
fi
if git show-ref --verify --quiet refs/remotes/origin/main; then
  ORIGIN_SHA="$(git rev-parse refs/remotes/origin/main)"
  if [[ "${ORIGIN_SHA}" != "${EXPECTED_SHA}" ]]; then
    printf '%s\n' "[FAIL] origin/main (${ORIGIN_SHA}) 与 ADG_RELEASE_SHA (${EXPECTED_SHA}) 不一致" >&2
    exit 1
  fi
fi

if [[ ! -f "${COMPOSE_FILE}" ]]; then
  printf '%s\n' "[FAIL] 缺少隔离 Compose 定义文件: ${COMPOSE_FILE}" >&2
  exit 1
fi
if [[ ! -f "${ENV_FILE}" || -L "${ENV_FILE}" ]]; then
  printf '%s\n' "[FAIL] 缺少独立环境文件或检测到符号链接: ${ENV_FILE}" >&2
  exit 1
fi

RESOLVED_ORIGIN="$(python3 - "${APP_ROOT}" "${ENV_FILE}" "${PUBLIC_ORIGIN_EXPECTED}" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from deploy.rollout_isolated import env_fields, validate_auth
from ad_growth.public_origin import validate_public_origin

root = Path(sys.argv[1])
env_path = Path(sys.argv[2])
if env_path.stat().st_mode & 0o077:
    raise SystemExit("[FAIL] ENV_FILE 权限必须为 600")
fields = env_fields(env_path)
validate_auth(fields, root)
origin = validate_public_origin(fields.get("APP_PUBLIC_ORIGIN", ""))
wanted = sys.argv[3].strip()
if wanted and validate_public_origin(wanted) != origin:
    raise SystemExit(f"[FAIL] APP_PUBLIC_ORIGIN ({origin}) 与期望域名 ({wanted}) 不匹配")
print(origin)
PY
)"

if [[ "${ADG_BUILD_ON_HOST:-false}" == "true" ]]; then
  docker build --platform linux/amd64 --build-arg "ADG_RELEASE_SHA=${EXPECTED_SHA}" -t "${ADG_IMAGE}" "${APP_ROOT}"
fi

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
PRE_BACKUP="${ADG_BACKUP_DIR}/pre-v60-${EXPECTED_SHA:0:12}-${STAMP}"
mkdir -p "${PRE_BACKUP}"
chmod 700 "${PRE_BACKUP}"
cp -p "${ENV_FILE}" "${PRE_BACKUP}/env.prod"
chmod 600 "${PRE_BACKUP}/env.prod"
for slot_db in "${ADG_DATA_DIR}"/ad_growth*.duckdb "${ADG_DATA_DIR}"/ad_growth*.duckdb.wal; do
  cp -p "${slot_db}" "${PRE_BACKUP}/$(basename "${slot_db}")"
  chmod 600 "${PRE_BACKUP}/$(basename "${slot_db}")"
done

python3 "${APP_ROOT}/deploy/rollout_isolated.py" \
  --sha "${EXPECTED_SHA}" \
  --image "${ADG_IMAGE}" \
  --project "${COMPOSE_PROJECT_NAME}" \
  --public-origin "${RESOLVED_ORIGIN}" \
  --env-file "${ENV_FILE}" \
  --data-dir "${ADG_DATA_DIR}" \
  --backup-dir "${ADG_BACKUP_DIR}" \
  --bind-ip "${ADG_BIND_ADDR}" \
  --port "${ADG_BIND_PORT}" \
  --version "${EXPECTED_VERSION}"

CONTAINER_ID="$(docker ps -q --filter "label=com.docker.compose.project=${COMPOSE_PROJECT_NAME}" --filter "label=com.docker.compose.service=ad-growth")"
if [[ -z "${CONTAINER_ID}" ]]; then
  printf '%s\n' "[FAIL] 未找到运行中的 ${COMPOSE_PROJECT_NAME} ad-growth 容器" >&2
  exit 1
fi

docker exec -e EXPECTED_ORIGIN="${RESOLVED_ORIGIN}" -e EXPECTED_VERSION="${EXPECTED_VERSION}" "${CONTAINER_ID}" python - <<'PY'
import json, os, urllib.request
from ad_growth.security import create_session_token

with urllib.request.urlopen("http://127.0.0.1:8000/healthz", timeout=5) as r:
    hz = json.load(r)
assert hz.get("status") == "ok" and hz.get("version") == os.environ["EXPECTED_VERSION"] and hz.get("auth_enabled") is True, hz

cookie = "ad_growth_session=" + create_session_token({"username": "v60-release-audit", "role": "admin"}, ttl_hours=1)
headers = {"Cookie": cookie, "X-ADG-Workspace": "sandbox"}

def get_json(path: str):
    req = urllib.request.Request("http://127.0.0.1:8000" + path, headers=headers)
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.load(resp)

manifest = get_json("/api/v4/mcp-manifest")
assert manifest["tool_count"] == 68, f"expected 68 tools, got {manifest['tool_count']}"
assert len(manifest["async_job_tools"]["heavy_tools"]) == 15, "expected 15 heavy async tools"
assert manifest["canonical_mcp_url"] == os.environ["EXPECTED_ORIGIN"] + "/mcp", manifest["canonical_mcp_url"]

cats = get_json("/api/v6/categories")
cat_ids = {c["category_id"] for c in (cats.get("categories") or [])}
assert {"pump_core", "intimate_bra", "feeding_gear", "baby_monitor_bm04"} <= cat_ids, cat_ids

payers = get_json("/api/v6/official-payers")
payer_locs = {p["payer_id"]: p["registered_location"] for p in (payers.get("payers") or [])}
assert payer_locs.get("payer_hk_lute") == "HK" and payer_locs.get("payer_us_root") == "US" and payer_locs.get("payer_cn_sz_root") == "CN", payer_locs
print("[OK] v6.0.0 sandbox $0 contract verified: 68 tools (15 heavy), 4 categories (incl. BM04), 3 official Google legal entities (HK/US/CN)")
PY

printf '[OK] %s 已完成 AD-Growth v%s (%s) 隔离升级与零外呼契约验收\n' "${RESOLVED_ORIGIN}" "${EXPECTED_VERSION}" "${EXPECTED_SHA}"
