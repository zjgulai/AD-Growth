"""Release one isolated Compose app with immutable images and standalone rollback."""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ad_growth.public_origin import validate_public_origin


class ReleaseError(RuntimeError):
    pass


def command(args: list[str], *, required: bool = True) -> str:
    result = subprocess.run(args, capture_output=True, text=True)
    if required and result.returncode:
        raise ReleaseError(f"command failed: {args[0]} (exit {result.returncode})")
    return result.stdout.strip() if result.returncode == 0 else ""


def env_fields(path: Path) -> dict[str, str]:
    result = {}
    for line in path.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            key = key.strip()
            if key in result:
                raise ReleaseError('duplicate environment key')
            result[key] = value.strip()
    return result


def expected_origin(args: argparse.Namespace, fields: dict[str, str]) -> str:
    wanted = validate_public_origin(args.public_origin)
    actual = validate_public_origin(fields.get('APP_PUBLIC_ORIGIN', ''))
    if actual != wanted:
        raise ReleaseError('public origin mismatch')
    return wanted


def validate_auth(fields: dict[str, str], root: Path) -> None:
    if fields.get('AUTH_ENABLED') != 'true' or fields.get('COOKIE_SECURE') != 'true':
        raise ReleaseError('production authentication and secure cookies required')
    secret = fields.get('SESSION_SECRET', '')
    examples = [env_fields(p) for p in (root / '.env.example', root / '.env.prod.example') if p.is_file()]
    if (not re.fullmatch(r'[a-f0-9]{64}', secret) or len(set(secret)) < 8
            or any(secret == example.get('SESSION_SECRET') for example in examples)):
        raise ReleaseError('generate an independent SESSION_SECRET with secrets.token_hex(32)')
    try:
        users = json.loads(fields.get('AUTH_USERS_JSON', '[]'))
        if not isinstance(users, list) or not any(u.get('role') == 'admin' and u.get('username') for u in users):
            raise ValueError
        for user in users:
            password = user.get('password', '')
            if (not isinstance(password, str) or not password
                    or any(token in password.lower() for token in ('<', '>', 'replace-with', 'change-me', 'changeme', 'your-password'))):
                raise ValueError
            if password.startswith('sha256:') and not re.fullmatch(r'sha256:[a-f0-9]{64}', password):
                raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise ReleaseError('valid non-placeholder administrator and user credentials required') from None


def validate(args: argparse.Namespace) -> tuple[Path, dict[str, str], str]:
    root = Path(__file__).resolve().parents[1]
    if not re.fullmatch(r'[a-f0-9]{40}', args.sha):
        raise ReleaseError('full release SHA required')
    if not re.fullmatch(r'ad-growth-[a-z0-9][a-z0-9-]{0,40}', args.project):
        raise ReleaseError('use a dedicated ad-growth-* project')
    if not re.fullmatch(r'[a-zA-Z0-9./_:@-]+', args.image):
        raise ReleaseError('invalid image reference')
    bind = ipaddress.ip_address(args.bind_ip)
    if bind.is_unspecified or bind.is_multicast or not (bind.is_private or bind.is_loopback):
        raise ReleaseError('bind only a loopback or private gateway address')
    if not 1024 <= args.port <= 65535:
        raise ReleaseError('invalid port')
    for path in (args.env_file, args.data_dir, args.backup_dir):
        if not path.is_absolute() or path.is_symlink():
            raise ReleaseError('use absolute non-symlink paths')
    if not args.env_file.is_file() or args.env_file.stat().st_mode & 0o077:
        raise ReleaseError('environment must exist with mode 600')
    fields = env_fields(args.env_file)
    expected_origin(args, fields)
    validate_auth(fields, root)
    if not args.data_dir.is_dir() or args.data_dir.stat().st_uid != 10001:
        raise ReleaseError('prepare an isolated data directory owned by UID 10001')
    if args.backup_dir == args.data_dir or args.data_dir in args.backup_dir.parents:
        raise ReleaseError('backup must be outside runtime data')
    if command(['git', '-C', str(root), 'rev-parse', 'HEAD']) != args.sha:
        raise ReleaseError('source SHA mismatch')
    if command(['git', '-C', str(root), 'status', '--porcelain', '--untracked-files=no', '--ignore-submodules=all']):
        raise ReleaseError('tracked release files are dirty')
    image = json.loads(command(['docker', 'image', 'inspect', args.image]))[0]
    if image.get('Architecture') != 'amd64' or image.get('Os') != 'linux':
        raise ReleaseError('tested linux/amd64 image required')
    if (image.get('Config', {}).get('Labels') or {}).get('org.opencontainers.image.revision') != args.sha:
        raise ReleaseError('image revision does not match release SHA')
    return root, fields, image['Id']


def health(bind: str, port: int, version: str) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    address = f'[{bind}]' if ':' in bind else bind
    origin = f'http://{address}:{port}'
    for _ in range(45):
        try:
            with opener.open(origin + '/healthz', timeout=3) as response:
                body = json.load(response)
            if body.get('status') == 'ok' and body.get('version') == version and body.get('auth_enabled') is True:
                break
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(2)
    else:
        raise ReleaseError('health check timed out')
    try:
        opener.open(origin + '/api/v5/category-blitz/registry', timeout=5)
    except urllib.error.HTTPError as error:
        if error.code == 401:
            return
    raise ReleaseError('anonymous API access was not rejected')


def verify_running(container: str, image_id: str, origin: str) -> None:
    info = json.loads(command(['docker', 'inspect', container]))[0]
    if info['Image'] != image_id:
        raise ReleaseError('running image identity mismatch')
    # Keep the short-lived local session in-container; never print its token or read the vault.
    code = """import json,urllib.request
from ad_growth.security import create_session_token
cookie='ad_growth_session='+create_session_token({'username':'release-verifier','role':'admin'},ttl_hours=1)
request=urllib.request.Request('http://127.0.0.1:8000/api/v4/mcp-manifest',headers={'Cookie':cookie})
with urllib.request.urlopen(request,timeout=5) as response: result=json.load(response)
print(json.dumps({'canonical':result['canonical_mcp_url']}))
"""
    result = json.loads(command(['docker', 'exec', container, 'python', '-c', code]))
    if result.get('canonical') != origin + '/mcp':
        raise ReleaseError('running public origin mismatch')


def write_compose_snapshot(path: Path, definition: dict) -> None:
    # Dollar escaping prevents secrets from being interpreted as Compose substitutions.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(_escape_dollars(definition), stream, ensure_ascii=False, indent=2)
    path.chmod(0o600)


def _escape_dollars(value):
    if isinstance(value, str):
        return value.replace('$', '$$')
    if isinstance(value, list):
        return [_escape_dollars(item) for item in value]
    if isinstance(value, dict):
        return {key:_escape_dollars(item) for key,item in value.items()}
    return value


def rollback_definition(applied: dict, old: dict) -> dict:
    definition = copy.deepcopy(applied)
    if set(definition.get('services', {})) != {'ad-growth'}:
        raise ReleaseError('previous applied definition is not an isolated application')
    service = definition['services']['ad-growth']
    if service.get('image') != old['Image']:
        raise ReleaseError('previous applied image does not match running container')
    service.pop('env_file', None)
    service['environment'] = dict(entry.split('=', 1) for entry in old['Config']['Env'])
    service['image'] = old['Image']
    service['pull_policy'] = 'never'
    return definition


def release(args: argparse.Namespace) -> dict[str, object]:
    root, fields, image_id = validate(args)
    origin = expected_origin(args, fields)
    compose = root / 'deploy/docker-compose.isolated.yml'
    os.environ.update(ADG_IMAGE=image_id, ADG_ENV_FILE=str(args.env_file), ADG_DATA_DIR=str(args.data_dir),
                      ADG_BIND_IP=args.bind_ip, ADG_HOST_PORT=str(args.port))
    cli = ['docker', 'compose', '-p', args.project, '--env-file', str(args.env_file), '-f', str(compose)]
    candidate = json.loads(command(cli + ['config', '--format', 'json']))
    if set(candidate.get('services', {})) != {'ad-growth'}:
        raise ReleaseError('candidate must contain only ad-growth')
    candidate['services']['ad-growth']['image'] = image_id
    candidate['services']['ad-growth']['pull_policy'] = 'never'
    candidate['services']['ad-growth'].pop('env_file', None)
    state_path = args.env_file.parent / (args.project + '-applied.json')
    marker_path = args.env_file.parent / (args.project + '-initializing.json')
    if state_path.is_symlink() or marker_path.is_symlink():
        raise ReleaseError('release state cannot be a symlink')
    identity = {'project':args.project, 'image':image_id, 'data_dir':str(args.data_dir.resolve()),
                'bind_ip':args.bind_ip, 'port':args.port, 'public_origin':origin}
    resuming = False
    if not state_path.exists() and marker_path.exists():
        if not marker_path.is_file() or marker_path.stat().st_mode & 0o077:
            raise ReleaseError('private first-install recovery state required')
        if json.loads(marker_path.read_text()) != identity:
            raise ReleaseError('first-install recovery identity mismatch')
        resuming = True
    ids = command(['docker', 'ps', '-aq', '--filter', f'label=com.docker.compose.project={args.project}']).split()
    if len(ids) > 1:
        raise ReleaseError('project contains other containers; refuse shared project')
    old = json.loads(command(['docker', 'inspect', ids[0]]))[0] if ids else None
    previous = None
    if old:
        if (old['Config'].get('Labels') or {}).get('com.docker.compose.service') != 'ad-growth':
            raise ReleaseError('project service does not belong to this release')
        mounts = [m for m in old.get('Mounts', []) if m.get('Destination') == '/app/data']
        if len(mounts) != 1 or Path(mounts[0]['Source']).resolve() != args.data_dir.resolve():
            raise ReleaseError('existing project uses another data directory')
        if old.get('HostConfig', {}).get('PortBindings', {}) != {'8000/tcp': [{'HostIp':args.bind_ip, 'HostPort':str(args.port)}]}:
            raise ReleaseError('existing project binds another address or port')
        if state_path.is_file() and not state_path.stat().st_mode & 0o077:
            previous = rollback_definition(json.loads(state_path.read_text()), old)
        elif not resuming or old['Image'] != image_id:
            raise ReleaseError('private previous applied definition required for update')
    elif list(args.data_dir.iterdir()) and not resuming:
        raise ReleaseError('first installation requires a new empty data directory')
    if old is None and not resuming:
        fd = os.open(marker_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as stream:
            json.dump(identity, stream)
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    backup = args.backup_dir / f'{args.sha[:12]}-{stamp}'
    backup.mkdir(parents=True, mode=0o700, exist_ok=False)
    backup.chmod(0o700)
    shutil.copy2(args.env_file, backup / 'env.prod')
    (backup / 'env.prod').chmod(0o600)
    write_compose_snapshot(backup / 'candidate.json', candidate)
    execute = ['docker', 'compose', '-p', args.project, '-f', str(backup / 'candidate.json')]
    if previous is not None:
        write_compose_snapshot(backup / 'rollback.json', previous)
    try:
        if old:
            command(execute + ['stop', 'ad-growth'])
        for path in [*args.data_dir.glob('ad_growth*.duckdb'), *args.data_dir.glob('ad_growth*.duckdb.wal')]:
            if path.is_symlink():
                raise ReleaseError('database symlinks are not supported')
            shutil.copy2(path, backup / path.name)
            (backup / path.name).chmod(0o600)
        command(execute + ['up', '-d', '--no-build', '--no-deps', 'ad-growth'])
        health(args.bind_ip, args.port, args.version)
        container = command(execute + ['ps', '-q', 'ad-growth'])
        verify_running(container, image_id, origin)
        state_temp = state_path.with_suffix('.pending')
        fd = os.open(state_temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as stream:
            json.dump(candidate, stream, ensure_ascii=False, indent=2)
        state_temp.replace(state_path)
    except BaseException:
        if previous is not None:
            command(['docker', 'compose', '-p', args.project, '-f', str(backup / 'rollback.json'),
                     'up', '-d', '--no-build', '--no-deps', 'ad-growth'])
        else:
            command(execute + ['stop', 'ad-growth'], required=False)
        raise
    report = {'status':'PASS', 'sha':args.sha, 'project':args.project, 'image':image_id,
              'backup':str(backup), 'first_install':previous is None, 'public_origin':origin,
              'container_id':container, 'data_restored':False,
              'note':'Image/environment/Compose rollback only; database recovery is manual'}
    (backup / 'release-receipt.json').write_text(json.dumps(report, indent=2))
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    for key in ('sha', 'image', 'project', 'public-origin'):
        parser.add_argument('--' + key, required=True)
    for key in ('env-file', 'data-dir', 'backup-dir'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--bind-ip', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=18100)
    parser.add_argument('--version', default='5.0.1-live-collection')
    try:
        print(json.dumps(release(parser.parse_args()), ensure_ascii=False))
    except (ReleaseError, OSError, ValueError, KeyError) as error:
        parser.exit(1, f'[FAIL] {type(error).__name__}: {error}\n')


if __name__ == '__main__':
    main()
