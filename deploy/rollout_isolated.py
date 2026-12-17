"""Release one isolated Compose application, with cold backups and scoped rollback."""
from __future__ import annotations

import argparse
import datetime as dt
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request


class ReleaseError(RuntimeError):
    pass


def command(args: list[str], *, required: bool = True) -> str:
    result = subprocess.run(args, capture_output=True, text=True)
    if required and result.returncode:
        # Compose errors may contain environment values; leave secrets out of console reports.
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


def validate(args: argparse.Namespace) -> tuple[Path, dict[str, str]]:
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
    fields = env_fields(args.env_file)
    if fields.get('AUTH_ENABLED') != 'true' or fields.get('COOKIE_SECURE') != 'true':
        raise ReleaseError('production authentication and secure cookies required')
    if len(fields.get('SESSION_SECRET', '')) < 32:
        raise ReleaseError('independent SESSION_SECRET of at least 32 characters required')
    if not fields.get('APP_PUBLIC_ORIGIN', '').startswith('https://'):
        raise ReleaseError('explicit HTTPS public origin required')
    try:
        users = json.loads(fields.get('AUTH_USERS_JSON', '[]'))
        if not any(u.get('role') == 'admin' and u.get('username') and u.get('password') for u in users):
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise ReleaseError('valid production administrator registry required') from None
    return root, fields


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


def release(args: argparse.Namespace) -> dict[str, object]:
    root, fields = validate(args)
    compose = root / 'deploy/docker-compose.isolated.yml'
    reserved = {
        'ADG_IMAGE': args.image, 'ADG_ENV_FILE': str(args.env_file), 'ADG_DATA_DIR': str(args.data_dir),
        'ADG_BIND_IP': args.bind_ip, 'ADG_HOST_PORT': str(args.port),
    }
    os.environ.update(reserved)
    cli = ['docker', 'compose', '-p', args.project, '--env-file', str(args.env_file), '-f', str(compose)]
    command(cli + ['config', '--quiet'])
    ids = command(['docker', 'ps', '-aq', '--filter', f'label=com.docker.compose.project={args.project}']).split()
    if len(ids) > 1:
        raise ReleaseError('project contains other containers; refuse shared project')
    old = json.loads(command(['docker', 'inspect', ids[0]]))[0] if ids else None
    if old:
        labels = old['Config'].get('Labels') or {}
        if labels.get('com.docker.compose.service') != 'ad-growth':
            raise ReleaseError('project service does not belong to this release')
        mounts = [m for m in old.get('Mounts', []) if m.get('Destination') == '/app/data']
        if len(mounts) != 1 or Path(mounts[0]['Source']).resolve() != args.data_dir.resolve():
            raise ReleaseError('existing project uses another data directory')
        ports = old.get('HostConfig', {}).get('PortBindings', {})
        if ports != {'8000/tcp': [{'HostIp':args.bind_ip, 'HostPort':str(args.port)}]}:
            raise ReleaseError('existing project binds another address or port')
    elif list(args.data_dir.iterdir()):
        raise ReleaseError('first installation requires a new empty data directory')
    timestamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = args.backup_dir / f'{args.sha[:12]}-{timestamp}'
    backup.mkdir(parents=True, mode=0o700, exist_ok=False)
    backup.chmod(0o700)
    shutil.copy2(args.env_file, backup / 'env.prod')
    shutil.copy2(compose, backup / 'compose.yml')
    (backup / 'env.prod').chmod(0o600)
    rollback = None
    if old:
        # Reuse the old effective environment and image without reading or changing another project.
        old_env = dict(entry.split('=', 1) for entry in old['Config']['Env'])
        rollback = {'services': {'ad-growth': {'image': old['Image'], 'environment': old_env}}}
        (backup / 'rollback.json').write_text(json.dumps(rollback))
        (backup / 'rollback.json').chmod(0o600)
    stopped = False
    try:
        if old:
            stopped = True
            command(cli + ['stop', 'ad-growth'])
        for path in [*args.data_dir.glob('ad_growth*.duckdb'), *args.data_dir.glob('ad_growth*.duckdb.wal')]:
            if path.is_symlink():
                raise ReleaseError('database symlinks are not supported')
            shutil.copy2(path, backup / path.name)
            (backup / path.name).chmod(0o600)
        command(cli + ['up', '-d', '--no-build', '--no-deps', 'ad-growth'])
        health(args.bind_ip, args.port, args.version)
    except BaseException:
        if rollback is not None and stopped:
            command(cli + ['-f', str(backup / 'rollback.json'), 'up', '-d', '--no-build', '--no-deps', 'ad-growth'])
        else:
            command(cli + ['stop', 'ad-growth'], required=False)
        raise
    report = {'status': 'PASS', 'sha': args.sha, 'project': args.project, 'image': args.image,
              'backup': str(backup), 'first_install': old is None, 'public_origin': fields['APP_PUBLIC_ORIGIN'],
              'container_id': command(cli + ['ps', '-q', 'ad-growth']), 'data_restored': False,
              'note': 'Image/environment rollback only; no automatic database restoration or other service changes'}
    (backup / 'release-receipt.json').write_text(json.dumps(report, indent=2))
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--sha', required=True)
    parser.add_argument('--image', required=True)
    parser.add_argument('--project', required=True)
    parser.add_argument('--env-file', type=Path, required=True)
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--backup-dir', type=Path, required=True)
    parser.add_argument('--bind-ip', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=18100)
    parser.add_argument('--version', default='5.0.1-live-collection')
    args = parser.parse_args()
    try:
        print(json.dumps(release(args), ensure_ascii=False))
    except (ReleaseError, OSError, ValueError, KeyError) as error:
        parser.exit(1, f'[FAIL] {type(error).__name__}: {error}\n')


if __name__ == '__main__':
    main()
