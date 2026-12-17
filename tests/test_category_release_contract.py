"""Release assertions for wiring, source honesty and async MCP handoff."""
import asyncio
import json
from pathlib import Path

from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

import app as app_module
import mcp_server
from ad_growth import __version__
from ad_growth.mcp_catalog_meta import TOOL_METADATA, HEAVY_ASYNC_TOOLS
from ad_growth.mcp_jobs import get_job_registry

ROOT = Path(__file__).resolve().parents[1]


def test_release_version_and_static_assets_agree():
    client = TestClient(app_module.app)
    assert client.get('/healthz').json()['version'] == __version__ == '5.0.1-live-collection'
    soup = BeautifulSoup(client.get('/').text, 'html.parser')
    assert soup.select_one('#category-blitz-mount')
    assert not soup.select('#tile-grid')
    assets = [node['src'] for node in soup.select('script[src]')]
    assert assets.count('/static/category_blitz.js?v=5.0.1') == 1
    assert len(soup.select('button.nav-link')) == 5
    for i, count in enumerate((3, 7, 5, 6, 2), start=1):
        buttons = soup.select(f'#sub-0{i}-seg button.seg-item')
        assert len(buttons) == count
        assert all('hidden' not in b.attrs and 'display:none' not in b.get('style', '') for b in buttons)
    craft = (ROOT / 'static/ui_craft.js').read_text()
    assert '更多工具' not in craft
    assert 'seg-overflow-item' not in craft
    warroom = (ROOT / 'static/warroom.js').read_text()
    assert 'startCategoryStream(' not in warroom
    assert 'initMatrixTiles(' not in warroom
    blitz = (ROOT / 'static/category_blitz.js').read_text()
    assert 'ensureDims' not in blitz
    assert 'new EventSource' in blitz


def test_new_mcp_tools_are_registered_and_executable():
    tools = mcp_server.mcp._tool_manager._tools
    assert len(tools) == len(TOOL_METADATA) == 60
    for name in ('run_category_blitz_teardown', 'generate_category_whitespace_counter_play'):
        assert name in tools
        ann = tools[name].annotations
        assert all(isinstance(getattr(ann, k), bool) for k in ('readOnlyHint', 'destructiveHint', 'idempotentHint', 'openWorldHint'))
    assert 'run_category_blitz_teardown' in HEAVY_ASYNC_TOOLS
    client = TestClient(app_module.app)
    response = client.post('/mcp', json={'jsonrpc':'2.0', 'id':1, 'method':'tools/call', 'params':{
        'name':'run_category_blitz_teardown', 'arguments':{'max_ads':32},
    }})
    body = response.json()
    assert 'error' not in body
    payload = json.loads(body['result']['content'][0]['text'])
    assert payload['processed_ads'] == 32
    assert payload['cost_receipt']['total_cost_usd'] == 0
    assert payload['data_source_mode'] == 'synthetic_corpus'


def test_category_mcp_zero_wait_returns_real_async_job():
    registry = get_job_registry()
    client = TestClient(app_module.app)
    response = client.post('/mcp', headers={'X-MCP-Wait-Budget-Sec':'0', 'X-ADG-Workspace':'sandbox'}, json={
        'jsonrpc':'2.0', 'id':2, 'method':'tools/call', 'params':{
            'name':'run_category_blitz_teardown', 'arguments':{'max_ads':640},
        },
    })
    payload = json.loads(response.json()['result']['content'][0]['text'])
    assert payload['status'] == 'ACCEPTED_ASYNC_RUNNING'
    result = asyncio.run(registry.wait_status(payload['job_id'], 10, 'admin'))
    assert result['status'] == 'COMPLETED'
    content = json.loads(result['result'])
    assert content['processed_ads'] == 640
    assert content['workspace_slot'] == 'sandbox'


def test_category_unauthenticated_and_live_requests_fail_closed(monkeypatch):
    client = TestClient(app_module.app)
    monkeypatch.setenv('AUTH_ENABLED', 'true')
    for path in ('registry', 'latest', 'stream'):
        assert client.get('/api/v5/category-blitz/' + path).status_code == 401
    monkeypatch.setenv('AUTH_ENABLED', 'false')
    response = client.get('/api/v5/category-blitz/stream?mode=live_tri_key')
    assert response.status_code in (409, 422)


def test_counter_preview_inherits_resource_rate_limit(monkeypatch):
    from ad_growth.security import rate_limiter
    monkeypatch.setenv('AUTH_ENABLED', 'false')
    rate_limiter.reset()
    try:
        client = TestClient(app_module.app)
        codes = [client.post('/api/v5/category-blitz/steal-counter', json={'brand':'Baby Brezza'}).status_code for _ in range(13)]
        assert codes == [200] * 12 + [429]
    finally:
        rate_limiter.reset()


def test_rollout_requires_explicit_release_sha():
    import os
    import subprocess
    env = {k:v for k,v in os.environ.items() if k != 'ADG_RELEASE_SHA'}
    result = subprocess.run(['bash', 'deploy/rollout_and_verify_v50.sh', '--no-fetch'], cwd=ROOT, env=env, capture_output=True, text=True)
    assert result.returncode == 2
    assert 'ADG_RELEASE_SHA' in result.stdout


def test_rollout_refuses_mismatched_origin_before_docker(tmp_path):
    import os
    import shutil
    import subprocess
    repo = tmp_path / 'repo'
    repo.mkdir()
    def git(*args):
        return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()
    git('init', '-b', 'main')
    git('config', 'user.email', 'release-test@example.invalid')
    git('config', 'user.name', 'Release Test')
    tracked = repo / 'baseline'
    tracked.write_text('first')
    git('add', 'baseline')
    git('-c', 'commit.gpgsign=false', 'commit', '-m', 'first')
    original = git('rev-parse', 'HEAD')
    tracked.write_text('second')
    git('add', 'baseline')
    git('-c', 'commit.gpgsign=false', 'commit', '-m', 'second')
    expected = git('rev-parse', 'HEAD')
    git('update-ref', 'refs/remotes/origin/main', original)
    (repo / 'runtime_data').mkdir()
    (repo / '.env.prod').write_text('APP_HOST_PORT=8100\n')
    deploy = repo / 'deploy'
    deploy.mkdir()
    shutil.copy2(ROOT / 'deploy/rollout_and_verify_v50.sh', deploy)
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    sentinel = tmp_path / 'docker-called'
    fake_docker = bin_dir / 'docker'
    fake_docker.write_text('#!/bin/sh\nprintf called > "$DOCKER_SENTINEL"\nexit 99\n')
    fake_docker.chmod(0o700)
    env = {**os.environ, 'ADG_RELEASE_SHA':expected, 'DOCKER_SENTINEL':str(sentinel), 'PATH':str(bin_dir)+os.pathsep+os.environ['PATH']}
    result = subprocess.run(['bash', str(deploy / 'rollout_and_verify_v50.sh'), '--no-fetch'], env=env, capture_output=True, text=True)
    assert result.returncode == 1
    assert 'HEAD、origin/main、已验收 SHA 不一致' in result.stdout
    assert not sentinel.exists()
