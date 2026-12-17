"""Isolated rollout gate tests do not use Docker, provider keys or production data."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('rollout_isolated', ROOT / 'deploy/rollout_isolated.py')
assert SPEC and SPEC.loader
rollout = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rollout)
SHA = 'a' * 40


def args(tmp_path):
    env = tmp_path / 'env.prod'
    env.write_text('AUTH_ENABLED=true\nCOOKIE_SECURE=true\nSESSION_SECRET=' + 'fixture-' * 8 +
                   '\nAPP_PUBLIC_ORIGIN=https://example.invalid\nAUTH_USERS_JSON=' + json.dumps([
                       {'username':'fixture-admin', 'password':'not-real', 'role':'admin'}]) + '\n')
    env.chmod(0o600)
    data = tmp_path / 'data'
    data.mkdir()
    return SimpleNamespace(sha=SHA, image='ad-growth:test', project='ad-growth-test',
        env_file=env, data_dir=data, backup_dir=tmp_path / 'backups', bind_ip='127.0.0.1',
        port=18100, version='5.0.1-live-collection', public_origin='https://example.invalid')


@pytest.mark.parametrize('field,value,expected', [('sha','short', 'full release SHA'),
    ('project','lighthouse', 'dedicated ad-growth'), ('project','ad-growth-../other', 'dedicated ad-growth'),
    ('bind_ip','0.0.0.0', 'loopback or private'), ('bind_ip','8.8.8.8', 'loopback or private'),
    ('port',80, 'invalid port')])
def test_invalid_target_fails_before_docker(tmp_path, monkeypatch, field, value, expected):
    options = args(tmp_path)
    setattr(options, field, value)
    monkeypatch.setattr(rollout, 'command', lambda *a, **k: pytest.fail('Docker/Git dispatch'))
    with pytest.raises(rollout.ReleaseError, match=expected):
        rollout.validate(options)


def test_open_environment_file_rejected_before_docker(tmp_path, monkeypatch):
    options = args(tmp_path)
    options.env_file.chmod(0o644)
    monkeypatch.setattr(rollout, 'command', lambda *a, **k: pytest.fail('Docker/Git dispatch'))
    with pytest.raises(rollout.ReleaseError, match='mode 600'):
        rollout.validate(options)


class _DataDir:
    """本机无法 chown 到 10001，而 validate 只读目录性与 st_uid，用替身覆盖该门禁。"""

    def __init__(self, path, uid):
        self._path, self._uid = path, uid

    def is_absolute(self):
        return True

    def is_symlink(self):
        return False

    def is_dir(self):
        return True

    def stat(self):
        return SimpleNamespace(st_uid=self._uid)

    def __fspath__(self):
        return str(self._path)


def auth_ready(tmp_path, *, uid=10001):
    """默认 fixture 的 SESSION_SECRET 非 hex，会在 auth 门禁先抛出；此处放行到 git/docker 门禁。"""
    import secrets
    options = args(tmp_path)
    options.env_file.write_text('AUTH_ENABLED=true\nCOOKIE_SECURE=true\nSESSION_SECRET=' + secrets.token_hex(32) +
                   '\nAPP_PUBLIC_ORIGIN=https://example.invalid\nAUTH_USERS_JSON=' + json.dumps([
                       {'username':'fixture-admin', 'password':'not-real', 'role':'admin'}]) + '\n')
    options.env_file.chmod(0o600)
    options.data_dir = _DataDir(options.data_dir, uid)
    return options


def fake_dispatch(**overrides):
    image = {'Architecture': 'amd64', 'Os': 'linux', 'Id': 'sha256:' + 'f' * 64,
             'Config': {'Labels': {'org.opencontainers.image.revision': SHA}}}

    def command(argv, **kwargs):
        joined = ' '.join(argv)
        if 'rev-parse' in joined:
            return overrides.get('sha', SHA)
        if 'status --porcelain' in joined:
            return overrides.get('status', '')
        if 'image inspect' in joined:
            return json.dumps([overrides.get('image', image)])
        raise AssertionError('unexpected dispatch: ' + joined)

    return command


def test_validate_returns_immutable_image_id_instead_of_tag(tmp_path, monkeypatch):
    options = auth_ready(tmp_path)
    monkeypatch.setattr(rollout, 'command', fake_dispatch())
    root, fields, image_id = rollout.validate(options)
    assert root == ROOT and fields['AUTH_ENABLED'] == 'true'
    assert image_id == 'sha256:' + 'f' * 64 and image_id != options.image


def test_validate_rejects_source_sha_drift(tmp_path, monkeypatch):
    options = auth_ready(tmp_path)
    monkeypatch.setattr(rollout, 'command', fake_dispatch(sha='b' * 40))
    with pytest.raises(rollout.ReleaseError, match='source SHA mismatch'):
        rollout.validate(options)


def test_validate_rejects_dirty_tracked_release_files(tmp_path, monkeypatch):
    options = auth_ready(tmp_path)
    monkeypatch.setattr(rollout, 'command', fake_dispatch(status=' M ad_growth/app.py'))
    with pytest.raises(rollout.ReleaseError, match='dirty'):
        rollout.validate(options)


@pytest.mark.parametrize('image,expected', [
    ({'Architecture': 'arm64', 'Os': 'linux', 'Id': 'sha256:' + 'f' * 64,
      'Config': {'Labels': {'org.opencontainers.image.revision': SHA}}}, 'linux/amd64'),
    ({'Architecture': 'amd64', 'Os': 'linux', 'Id': 'sha256:' + 'f' * 64,
      'Config': {'Labels': {'org.opencontainers.image.revision': 'b' * 40}}}, 'revision does not match')])
def test_validate_rejects_untested_image_identity(tmp_path, monkeypatch, image, expected):
    options = auth_ready(tmp_path)
    monkeypatch.setattr(rollout, 'command', fake_dispatch(image=image))
    with pytest.raises(rollout.ReleaseError, match=expected):
        rollout.validate(options)


def test_validate_requires_data_dir_owned_by_service_uid(tmp_path, monkeypatch):
    options = auth_ready(tmp_path, uid=0)
    monkeypatch.setattr(rollout, 'command', fake_dispatch())
    with pytest.raises(rollout.ReleaseError, match='UID 10001'):
        rollout.validate(options)


def test_duplicate_env_key_rejected(tmp_path):
    p = tmp_path / 'env'
    p.write_text('AUTH_ENABLED=true\nAUTH_ENABLED=false\n')
    with pytest.raises(rollout.ReleaseError, match='duplicate'):
        rollout.env_fields(p)


def setup_release(tmp_path, monkeypatch, *, existing=False, fail_health=False, mount_mismatch=False):
    options = args(tmp_path)
    (tmp_path / 'deploy').mkdir()
    (tmp_path / 'deploy/docker-compose.isolated.yml').write_text('services: {}\n')
    image_id = 'sha256:' + 'f' * 64
    monkeypatch.setattr(rollout, 'validate', lambda _: (tmp_path, {'APP_PUBLIC_ORIGIN':'https://example.invalid'}, image_id))
    if existing:
        (options.data_dir / 'ad_growth.duckdb').write_bytes(b'fixture database')
    events = []
    old = {'Config':{'Labels':{'com.docker.compose.service':'ad-growth'}, 'Env':['AUTH_ENABLED=true']},
           'HostConfig':{'PortBindings':{'8000/tcp':[{'HostIp':options.bind_ip,'HostPort':str(options.port)}]}},
           'Mounts':[{'Destination':'/app/data','Source':str(tmp_path / 'other' if mount_mismatch else options.data_dir)}],
           'Image':'sha256:fixture-old'}
    definition = {'services':{'ad-growth':{'image':old['Image'], 'environment':{'AUTH_ENABLED':'true'},
                  'ports':[{'target':8000,'published':str(options.port),'host_ip':options.bind_ip}],
                  'volumes':[{'type':'bind','source':str(options.data_dir),'target':'/app/data'}],
                  'networks':{'app':None}}}, 'networks':{'app':{'name':options.project+'_app'}}}
    if existing:
        state = options.env_file.parent / (options.project+'-applied.json')
        state.write_text(json.dumps(definition))
        state.chmod(0o600)
    def fake_command(argv, **kwargs):
        events.append(argv)
        if argv[-3:] == ['config', '--format', 'json']:
            candidate = json.loads(json.dumps(definition))
            candidate['services']['ad-growth']['image'] = image_id
            candidate['services']['ad-growth']['environment']['CANDIDATE_ONLY'] = 'must not survive rollback'
            return json.dumps(candidate)
        if argv[:3] == ['docker','ps','-aq']:
            return 'old-container' if existing else ''
        if argv[:2] == ['docker','inspect']:
            return json.dumps([old])
        if argv[-3:] == ['ps','-q','ad-growth']:
            return 'new-container'
        if 'up' in argv:
            copies = list(options.backup_dir.glob('*/ad_growth.duckdb'))
            if existing:
                assert copies and copies[0].read_bytes() == b'fixture database'
                assert any('stop' in call for call in events)
        return ''
    monkeypatch.setattr(rollout, 'command', fake_command)
    def health(*_):
        if fail_health: raise rollout.ReleaseError('fixture failed health')
    monkeypatch.setattr(rollout, 'health', health)
    monkeypatch.setattr(rollout, 'verify_running', lambda container, image, origin: None)
    return options, events


def test_empty_first_install_does_not_inspect_or_stop_other_containers(tmp_path, monkeypatch):
    options, events = setup_release(tmp_path, monkeypatch)
    report = rollout.release(options)
    assert report['status']=='PASS' and report['first_install']
    assert not any(call[:2]==['docker','inspect'] for call in events)
    assert not any('stop' in call for call in events)
    compose_calls = [call for call in events if call[:2]==['docker','compose']]
    assert all(['-p','ad-growth-test']==call[2:4] for call in compose_calls)
    assert (Path(report['backup'])/'env.prod').stat().st_mode & 0o077 == 0
    assert (Path(report['backup'])/'candidate.json').stat().st_mode & 0o077 == 0
    assert (options.env_file.parent/'ad-growth-test-applied.json').stat().st_mode & 0o077 == 0
    candidate = json.loads((Path(report['backup'])/'candidate.json').read_text())
    assert candidate['services']['ad-growth']['image'] == 'sha256:' + 'f' * 64
    assert candidate['services']['ad-growth']['image'] != options.image
    assert candidate['services']['ad-growth']['pull_policy'] == 'never'


def test_first_install_rejects_existing_data(tmp_path, monkeypatch):
    options, events = setup_release(tmp_path, monkeypatch)
    (options.data_dir/'user-data').write_text('preserve')
    with pytest.raises(rollout.ReleaseError, match='empty data'):
        rollout.release(options)
    assert not any('up' in call or 'stop' in call for call in events)
    assert (options.data_dir/'user-data').read_text()=='preserve'


def test_update_cold_backup_precedes_recreate_and_rolls_back_image(tmp_path, monkeypatch):
    options, events = setup_release(tmp_path, monkeypatch, existing=True, fail_health=True)
    with pytest.raises(rollout.ReleaseError, match='fixture failed health'):
        rollout.release(options)
    stop = next(i for i,c in enumerate(events) if 'stop' in c)
    ups = [(i,c) for i,c in enumerate(events) if 'up' in c]
    assert len(ups)==2 and stop<ups[0][0]<ups[1][0]
    assert any(p.endswith('/rollback.json') for p in ups[1][1])
    assert '--env-file' not in ups[1][1] and ups[1][1].count('-f') == 1
    restored = json.loads(next(options.backup_dir.glob('*/rollback.json')).read_text())
    assert restored['services']['ad-growth']['environment'] == {'AUTH_ENABLED':'true'}
    assert 'CANDIDATE_ONLY' not in json.dumps(restored)
    assert (options.data_dir/'ad_growth.duckdb').read_bytes()==b'fixture database'


def test_mount_mismatch_cannot_stop_another_instance(tmp_path, monkeypatch):
    options, events = setup_release(tmp_path, monkeypatch, existing=True, mount_mismatch=True)
    with pytest.raises(rollout.ReleaseError, match='another data'):
        rollout.release(options)
    assert not any('stop' in c or 'up' in c for c in events)


def test_first_install_failure_stops_only_new_service(tmp_path, monkeypatch):
    options, events = setup_release(tmp_path, monkeypatch, fail_health=True)
    with pytest.raises(rollout.ReleaseError, match='fixture failed health'):
        rollout.release(options)
    assert events[-1][-2:]==['stop','ad-growth']
    assert '-p' in events[-1] and 'ad-growth-test' in events[-1]
    marker = options.env_file.parent / (options.project + '-initializing.json')
    assert marker.stat().st_mode & 0o077 == 0


def test_isolated_compose_does_not_claim_public_gateway_ports():
    text = (ROOT/'deploy/docker-compose.isolated.yml').read_text()
    assert 'container_name:' not in text and 'external: true' not in text
    assert '${ADG_BIND_IP:-127.0.0.1}:${ADG_HOST_PORT:-18100}:8000' in text
    assert 'linux/amd64' in text and 'no-new-privileges:true' in text
    assert 'DATA_HUB_CACHE_DIR: /app/data/md_cache' in text
    assert 'data/md_cache/' in (ROOT/'.dockerignore').read_text().splitlines()


@pytest.mark.parametrize('mismatch', ['port', 'bind', 'service'])
def test_existing_project_identity_is_checked_before_stop(tmp_path, monkeypatch, mismatch):
    options, events = setup_release(tmp_path, monkeypatch, existing=True)
    original = rollout.command
    def mismatched(argv, **kwargs):
        result = original(argv, **kwargs)
        if argv[:2] == ['docker', 'inspect']:
            old = json.loads(result)[0]
            if mismatch == 'service':
                old['Config']['Labels']['com.docker.compose.service'] = 'other'
            else:
                old['HostConfig'] = {'PortBindings': {'8000/tcp': [{
                    'HostIp':'0.0.0.0' if mismatch == 'bind' else options.bind_ip,
                    'HostPort':'18999' if mismatch == 'port' else str(options.port)}]}}
            return json.dumps([old])
        return result
    monkeypatch.setattr(rollout, 'command', mismatched)
    with pytest.raises(rollout.ReleaseError):
        rollout.release(options)
    assert not any('stop' in c or 'up' in c for c in events)


def test_expected_public_origin_is_exact_and_strict(tmp_path):
    from ad_growth.config import _validate_public_origin
    options = args(tmp_path)
    fields = rollout.env_fields(options.env_file)
    assert rollout.expected_origin(options, fields) == _validate_public_origin('https://example.invalid')
    options.public_origin = 'https://know.luteos.com'
    with pytest.raises(rollout.ReleaseError, match='origin mismatch'):
        rollout.expected_origin(options, fields)
    options.public_origin = 'https://evil.example/?q=x'
    with pytest.raises(ValueError):
        rollout.expected_origin(options, fields)


def test_runtime_identity_rejects_wrong_image_and_origin(monkeypatch):
    image = 'sha256:' + 'f' * 64
    response = {'canonical':'https://know.luteos.com/mcp'}
    def command(argv, **kwargs):
        if argv[:2] == ['docker', 'inspect']:
            return json.dumps([{'Image':image}])
        return json.dumps(response)
    monkeypatch.setattr(rollout, 'command', command)
    rollout.verify_running('container', image, 'https://know.luteos.com')
    with pytest.raises(rollout.ReleaseError, match='image identity'):
        rollout.verify_running('container', 'sha256:' + 'e' * 64, 'https://know.luteos.com')
    response['canonical'] = 'https://aigc.sagegogo.com/mcp'
    with pytest.raises(rollout.ReleaseError, match='public origin'):
        rollout.verify_running('container', image, 'https://know.luteos.com')


def test_rollback_is_standalone_and_preserves_exact_old_environment(tmp_path):
    old_env = {'AUTH_ENABLED':'true', 'ONLY_OLD':'value', 'LITERAL':'${DO_NOT_EXPAND}'}
    old = {'Image':'sha256:' + 'a' * 64, 'Config':{'Env':[k+'='+v for k,v in old_env.items()]}}
    applied = {'services':{'ad-growth':{'image':old['Image'], 'environment':old_env,
               'ports':[{'target':8000,'published':'18100','host_ip':'127.0.0.1'}],
               'volumes':[{'type':'bind','source':str(tmp_path/'data'),'target':'/app/data'}],
               'networks':{'app':None},'restart':'unless-stopped'}},
               'networks':{'app':{'name':'ad-growth-test_app'}}}
    snapshot = rollout.rollback_definition(applied, old)
    assert snapshot['services']['ad-growth']['environment'] == old_env
    assert 'env_file' not in snapshot['services']['ad-growth']
    assert snapshot['services']['ad-growth']['image'] == old['Image']
    applied['services']['ad-growth']['environment']['CANDIDATE_ONLY'] = 'never restore'
    path = tmp_path/'rollback.json'
    rollout.write_compose_snapshot(path, snapshot)
    assert 'CANDIDATE_ONLY' not in path.read_text()
    assert '$${DO_NOT_EXPAND}' in path.read_text()
    assert path.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize('container_retained', [True, False])
def test_failed_first_install_can_resume_without_erasing_data(tmp_path, monkeypatch, container_retained):
    options, events = setup_release(tmp_path, monkeypatch, fail_health=True)
    original = rollout.command
    live = {'created': False}
    image_id = 'sha256:' + 'f' * 64
    def stateful(argv, **kwargs):
        if argv[:3] == ['docker', 'ps', '-aq'] and live['created']:
            return 'failed-first-container' if container_retained else ''
        if argv[:2] == ['docker', 'inspect'] and live['created']:
            return json.dumps([{'Image': image_id,
                'Config': {'Labels': {'com.docker.compose.service': 'ad-growth'}, 'Env': []},
                'HostConfig': {'PortBindings': {'8000/tcp': [{'HostIp': options.bind_ip, 'HostPort': str(options.port)}]}},
                'Mounts': [{'Destination': '/app/data', 'Source': str(options.data_dir)}]}])
        result = original(argv, **kwargs)
        if 'up' in argv:
            live['created'] = True
            (options.data_dir / 'ad_growth.duckdb').write_bytes(b'preserve first boot data')
        return result
    monkeypatch.setattr(rollout, 'command', stateful)
    with pytest.raises(rollout.ReleaseError, match='fixture failed health'):
        rollout.release(options)
    assert not (options.env_file.parent / (options.project + '-applied.json')).exists()
    monkeypatch.setattr(rollout, 'health', lambda *_: None)
    result = rollout.release(options)
    assert result['status'] == 'PASS'
    assert (options.data_dir / 'ad_growth.duckdb').read_bytes() == b'preserve first boot data'
    assert (options.env_file.parent / (options.project + '-applied.json')).is_file()


def test_unrelated_nonempty_directory_cannot_use_resume_marker(tmp_path, monkeypatch):
    options, events = setup_release(tmp_path, monkeypatch)
    (options.data_dir / 'important').write_text('retain')
    marker = options.env_file.parent / (options.project + '-initializing.json')
    marker.write_text(json.dumps({'project': 'another-project'}))
    marker.chmod(0o600)
    with pytest.raises(rollout.ReleaseError):
        rollout.release(options)
    assert not any('up' in command or 'stop' in command for command in events)
    assert (options.data_dir / 'important').read_text() == 'retain'


def test_copied_production_template_cannot_pass_auth_gate():
    fields = rollout.env_fields(ROOT / '.env.prod.example')
    with pytest.raises(rollout.ReleaseError):
        rollout.validate_auth(fields, ROOT)


@pytest.mark.parametrize('secret', ['a' * 64, 'replace-me-' * 8, 'fixture-' * 8, ''])
def test_known_or_nongenerated_session_secret_rejected(tmp_path, secret):
    fields = rollout.env_fields(args(tmp_path).env_file)
    fields['SESSION_SECRET'] = secret
    with pytest.raises(rollout.ReleaseError, match='SESSION_SECRET'):
        rollout.validate_auth(fields, ROOT)


@pytest.mark.parametrize('password', ['<replace-with-strong-admin-password>', 'change-me', 'your-password', ''])
def test_placeholder_admin_rejected(tmp_path, password):
    import secrets
    fields = rollout.env_fields(args(tmp_path).env_file)
    fields['SESSION_SECRET'] = secrets.token_hex(32)
    fields['AUTH_USERS_JSON'] = json.dumps([{'username':'admin','password':password,'role':'admin'}])
    with pytest.raises(rollout.ReleaseError, match='administrator'):
        rollout.validate_auth(fields, ROOT)


def test_generated_secret_and_hashed_admin_are_accepted(tmp_path):
    import hashlib
    import secrets
    fields = rollout.env_fields(args(tmp_path).env_file)
    fields['SESSION_SECRET'] = secrets.token_hex(32)
    fields['AUTH_USERS_JSON'] = json.dumps([{'username':'admin','password':'sha256:' +
        hashlib.sha256(b'fixture-only-not-production').hexdigest(),'role':'admin'}])
    rollout.validate_auth(fields, ROOT)
