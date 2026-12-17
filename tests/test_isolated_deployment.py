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
        port=18100, version='5.0.1-live-collection')


@pytest.mark.parametrize('field,value', [('sha','short'), ('project','lighthouse'),
    ('project','ad-growth-../other'), ('bind_ip','0.0.0.0'), ('bind_ip','8.8.8.8'), ('port',80)])
def test_invalid_target_fails_before_docker(tmp_path, monkeypatch, field, value):
    options = args(tmp_path)
    setattr(options, field, value)
    monkeypatch.setattr(rollout, 'command', lambda *a, **k: pytest.fail('Docker/Git dispatch'))
    with pytest.raises(rollout.ReleaseError):
        rollout.validate(options)


def test_open_environment_file_rejected_before_docker(tmp_path, monkeypatch):
    options = args(tmp_path)
    options.env_file.chmod(0o644)
    monkeypatch.setattr(rollout, 'command', lambda *a, **k: pytest.fail('Docker/Git dispatch'))
    with pytest.raises(rollout.ReleaseError, match='mode 600'):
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
    monkeypatch.setattr(rollout, 'validate', lambda _: (tmp_path, {'APP_PUBLIC_ORIGIN':'https://example.invalid'}))
    if existing:
        (options.data_dir / 'ad_growth.duckdb').write_bytes(b'fixture database')
    events = []
    old = {'Config':{'Labels':{'com.docker.compose.service':'ad-growth'}, 'Env':['AUTH_ENABLED=true']},
           'HostConfig':{'PortBindings':{'8000/tcp':[{'HostIp':options.bind_ip,'HostPort':str(options.port)}]}},
           'Mounts':[{'Destination':'/app/data','Source':str(tmp_path / 'other' if mount_mismatch else options.data_dir)}],
           'Image':'sha256:fixture-old'}
    def fake_command(argv, **kwargs):
        events.append(argv)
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
