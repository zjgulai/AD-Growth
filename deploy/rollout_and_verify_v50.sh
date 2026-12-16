#!/usr/bin/env bash
# Single-container release: build first, cold-backup data, then recreate with image rollback.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
EXPECTED_VERSION=5.0.0-category-blitz
EXPECTED_SHA=${ADG_RELEASE_SHA:-}
[[ $EXPECTED_SHA =~ ^[a-f0-9]{40}$ ]] || { printf '%s\n' '[FAIL] 必须提供完整 ADG_RELEASE_SHA（已验收提交）'; exit 2; }
NO_FETCH=false
case "${1:-}" in
  --no-fetch) NO_FETCH=true ;;
  --live-tri-key) printf '%s\n' '[FAIL] v5 live_tri_key 未实现；禁止把演练当作实弹冒烟。' >&2; exit 2 ;;
  '') ;;
  *) printf '%s\n' '[FAIL] 仅支持 --no-fetch（已验证的 git bundle 分发）。' >&2; exit 2 ;;
esac
[[ -f .env.prod && -d runtime_data && ! -L .env.prod ]] || { printf '%s\n' '[FAIL] 缺少生产 .env.prod/runtime_data'; exit 1; }
[[ $(git branch --show-current) == main ]] || { printf '%s\n' '[FAIL] 只允许发布 main'; exit 1; }
[[ -z $(git status --porcelain --untracked-files=no --ignore-submodules=all) ]] || { printf '%s\n' '[FAIL] 生产跟踪文件存在改动'; exit 1; }
if [[ $NO_FETCH == false ]]; then
  git fetch origin main
  git merge --ff-only refs/remotes/origin/main
fi
SHA=$(git rev-parse HEAD)
[[ $SHA == "$EXPECTED_SHA" && $(git rev-parse refs/remotes/origin/main) == "$EXPECTED_SHA" ]] || { printf '%s\n' '[FAIL] HEAD、origin/main、已验收 SHA 不一致'; exit 1; }
# .env.prod is consumed by Compose, never sourced or echoed.
PORT=$(python3 - <<'PY'
import re
from pathlib import Path
values = re.findall(r'^APP_HOST_PORT\s*=\s*([0-9]+)\s*$', Path('.env.prod').read_text(), re.M)
port = int(values[-1]) if values else 8100
assert 1024 <= port <= 65535
print(port)
PY
)
BACKUP=/opt/ad-growth-backups/release-${SHA:0:12}-$(date +%Y%m%dT%H%M%S)
mkdir -p "$BACKUP"
chmod 700 "$BACKUP"
cp -p .env.prod "$BACKUP/env.prod"
git rev-parse HEAD > "$BACKUP/source-sha"
OLD_IMAGE=$(docker inspect --format '{{.Image}}' momcozy-ad-growth)
printf '%s\n' "$OLD_IMAGE" > "$BACKUP/image-id"
docker tag "$OLD_IMAGE" "momcozy-ad-growth:rollback-${SHA:0:12}"
docker compose --env-file .env.prod build ad-growth
stopped=false
rollback() {
  local rc=$?
  if [[ $rc != 0 && $stopped == true ]]; then
    printf '%s\n' '[FAIL] 发布失败，恢复前一镜像；数据备份保留。' >&2
    printf 'services:\n  ad-growth:\n    image: "%s"\n' "$OLD_IMAGE" > "$BACKUP/rollback.yml"
    docker compose --env-file .env.prod -f docker-compose.yml -f "$BACKUP/rollback.yml" up -d --no-build --no-deps ad-growth || true
  fi
  exit "$rc"
}
trap rollback EXIT
# DuckDB must be closed while copying; no developer DB or .env is transferred.
stopped=true
docker compose --env-file .env.prod stop ad-growth
shopt -s nullglob
DBS=(runtime_data/ad_growth*.duckdb runtime_data/ad_growth*.duckdb.wal)
[[ ${#DBS[@]} -gt 0 ]] || { printf '%s\n' '[FAIL] 未找到生产数据库'; exit 1; }
for db in "${DBS[@]}"; do cp -p "$db" "$BACKUP/$(basename "$db")"; done
docker compose --env-file .env.prod up -d --no-build --no-deps ad-growth
python3 - "$PORT" "$EXPECTED_VERSION" <<'PY'
import json, sys, time, urllib.request
from urllib.error import URLError
url = f'http://127.0.0.1:{int(sys.argv[1])}/healthz'
for attempt in range(45):
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            result = json.load(response)
        if result.get('status') == 'ok' and result.get('version') == sys.argv[2] and result.get('auth_enabled') is True:
            print('[OK] healthz version/auth verified')
            break
    except (URLError, OSError, ValueError):
        pass
    time.sleep(2)
else:
    raise SystemExit('[FAIL] health/version/auth timeout')
PY
if [[ -n ${ADG_SMOKE_MCP_TOKEN:-} ]]; then
  python3 - "$PORT" <<'PY'
import json, os, sys, urllib.request
url = f'http://127.0.0.1:{int(sys.argv[1])}/mcp'
headers = {'Authorization': 'Bearer '+os.environ['ADG_SMOKE_MCP_TOKEN'], 'X-ADG-Workspace':'sandbox', 'Content-Type':'application/json'}
def rpc(method, params):
    body = json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers), timeout=50) as response:
        out = json.load(response)
    if 'error' in out:
        raise SystemExit('[FAIL] MCP RPC returned error')
    return out['result']
tools = rpc('tools/list', {})['tools']
assert len(tools) == 60, 'MCP tool count mismatch'
print('[OK] authenticated MCP 60 tools; no paid calls made')
PY
else
  printf '%s\n' '[SKIP] 未提供 MCP token；工具数与交互由已登录浏览器验收。'
fi
stopped=false
printf '[OK] 发布 %s / %s；备份 %s\n' "$EXPECTED_VERSION" "$SHA" "$BACKUP"
printf '%s\n' '[NOTE] 单容器短暂重启；尚需浏览器截图验收，未运行付费实弹采集。'
