"""Monid SerpApi contracts use isolated responses; never access provider credentials."""
import asyncio
import json
import logging

import pytest

from ad_growth import category_live_sources as sources, data_hub_store as hub
from ad_growth.category_corpus import get_brand
from ad_growth.category_live_budget import BudgetBlocked, LiveBudget
from ad_growth.storage import AdGrowthStore
from ad_growth.workspace_slots import reset_current_slot, set_current_slot


@pytest.fixture
def store(tmp_path, monkeypatch):
    store = AdGrowthStore(str(tmp_path / 'monid.duckdb'))
    hub.update_policy(store, {'allow_monid_paid_wallet': True, 'max_cost_zero_lock': False,
                             'per_run_cap_usd': .5, 'daily_workspace_cap_usd': 5})
    monkeypatch.setenv('DATA_HUB_CACHE_DIR', str(tmp_path / 'cache'))
    monkeypatch.setattr(sources, 'resolve_secret', lambda *_: 'fixture-key')
    async def inspect(provider, endpoint, **kwargs):
        assert (provider, endpoint) == ('serpapi', '/google/ads')
        return {'price': {'type': 'PER_CALL', 'amount': {'value': .015, 'currency': 'USD'}},
                'input': {'queryParams': {'properties': {'q': {}, 'location': {}}}}}
    monkeypatch.setattr(sources, 'inspect_endpoint', inspect)
    return store


def response(data):
    return json.dumps(data).encode(), 'application/json'


def completed(output, **extra):
    return {'status': 'COMPLETED', 'runId': 'run-fixture', 'providerResponse': {'httpStatus': 200},
            'billing': {'reportedCost': {'value': 15000, 'unit': 'MICRO_DOLLAR', 'currency': 'USD'}},
            'output': output, **extra}


def search_result():
    return {'search_metadata': {'status': 'Success'}, 'ads': [
        {'title': 'pump', 'link': 'https://example.com/pump', 'description': 'source description'}],
        'organic_results': [{'title': 'not paid', 'link': 'https://example.com/organic'}]}


@pytest.mark.parametrize('envelope', ['direct', 'nested', 'file'])
def test_monid_result_shapes_preserve_ad_evidence(store, monkeypatch, envelope):
    seen = []
    async def fetch(url, **kwargs):
        seen.append((url, kwargs))
        if url.startswith('https://sfs.monid.ai/'):
            assert not any(k.lower() in {'authorization', 'cookie', 'x-api-key'} for k in kwargs['headers'])
            assert kwargs['max_redirects'] == 0 and kwargs['max_bytes'] <= 3000000
            return response(search_result())
        result = search_result()
        output = result if envelope == 'direct' else {'data': result}
        if envelope == 'file':
            output = {'data': {'download_link': 'https://sfs.monid.ai/result.json?signature=fixture',
                               'content_type': 'application/json'}}
        return response(completed(output))
    monkeypatch.setattr(sources, 'safe_fetch_bytes', fetch)
    budget = LiveBudget(store, .02)
    rows = asyncio.run(sources._monid(get_brand('eufy'), 'US', store, budget))
    assert len(rows) == 1 and rows[0]['source_type'] == 'paid_search_ad'
    assert rows[0]['body'] == 'source description'
    assert rows[0]['source_evidence']['upstream_provider'] == 'serpapi'
    assert budget.receipt()['reported_cost_usd'] == .015
    assert len(seen) == (2 if envelope == 'file' else 1)


@pytest.mark.parametrize('url', ['http://sfs.monid.ai/result', 'https://169.254.0.23/latest',
    'https://sfs.monid.ai.evil.example/result', 'https://sfs.monid.ai@evil.example/result',
    'https://evil@sfs.monid.ai/result', 'https://sfs.monid.ai:8443/result',
    'https://other.example/result', 'https://sfs.monid.ai/result#fragment'])
def test_monid_file_links_fail_closed_without_credential_forwarding(store, monkeypatch, url):
    calls = []
    async def fetch(target, **kwargs):
        calls.append(target)
        assert len(calls) == 1, 'Invalid file link must not be requested'
        return response(completed({'data': {'download_link': url}}))
    monkeypatch.setattr(sources, 'safe_fetch_bytes', fetch)
    budget = LiveBudget(store, .02)
    with pytest.raises(ValueError):
        asyncio.run(sources._monid(get_brand('eufy'), 'US', store, budget))
    assert budget.receipt()['total_cost_usd'] == .015


@pytest.mark.parametrize('output', [{}, {'data': {}}, {'error': 'upstream failed'},
    {'search_metadata': {'status': 'Error'}}, {'search_metadata': {'status': 'Processing'}},
    {'search_metadata': {'status': 'Success'}, 'ads': 'bad-shape'}])
def test_monid_invalid_result_cannot_be_cached_as_empty(store, monkeypatch, output):
    async def fetch(*args, **kwargs):
        return response(completed(output))
    monkeypatch.setattr(sources, 'safe_fetch_bytes', fetch)
    with pytest.raises(ValueError):
        asyncio.run(sources._monid(get_brand('eufy'), 'US', store, LiveBudget(store, .02)))


def test_successful_search_with_no_paid_ads_is_honest_empty(store, monkeypatch):
    async def fetch(*args, **kwargs):
        return response(completed({'search_metadata': {'status': 'Success'},
                                   'organic_results': [{'title': 'not an ad'}]}))
    monkeypatch.setattr(sources, 'safe_fetch_bytes', fetch)
    budget = LiveBudget(store, .02)
    assert asyncio.run(sources._monid(get_brand('eufy'), 'US', store, budget)) == []
    assert budget.receipt()['reported_cost_usd'] == .015


def test_quote_above_explicit_budget_never_posts(store, monkeypatch):
    async def forbidden(*args, **kwargs):
        pytest.fail('Budget exhausted before paid POST')
    monkeypatch.setattr(sources, 'safe_fetch_bytes', forbidden)
    with pytest.raises(BudgetBlocked):
        asyncio.run(sources._monid(get_brand('eufy'), 'US', store, LiveBudget(store, .01)))
    assert hub.spend_today_usd(store) == 0


def test_poll_cost_shape_and_double_status(store, monkeypatch):
    calls = []
    async def fetch(url, **kwargs):
        calls.append(url)
        if len(calls) == 1:
            return response({'status': 'RUNNING', 'runId': 'run-fixture'})
        return response(completed(search_result(), billing=None, cost={'value': .015, 'currency': 'USD'}))
    async def no_wait(*args):
        pass
    monkeypatch.setattr(sources.asyncio, 'sleep', no_wait)
    monkeypatch.setattr(sources, 'safe_fetch_bytes', fetch)
    budget = LiveBudget(store, .02)
    assert len(asyncio.run(sources._monid(get_brand('eufy'), 'US', store, budget))) == 1
    assert budget.receipt()['reported_cost_usd'] == .015 and not budget.receipt()['has_estimates']


def test_completed_gateway_with_upstream_error_does_not_download(store, monkeypatch):
    async def fetch(url, **kwargs):
        assert url == 'https://api.monid.ai/v1/run'
        return response(completed({'data': {'download_link': 'https://sfs.monid.ai/result'}},
                                  providerResponse={'httpStatus': 503}))
    monkeypatch.setattr(sources, 'safe_fetch_bytes', fetch)
    with pytest.raises(ValueError, match='monid_not_completed'):
        asyncio.run(sources._monid(get_brand('eufy'), 'US', store, LiveBudget(store, .02)))


def test_old_monid_cache_does_not_suppress_new_supplier_call(store, monkeypatch):
    token = set_current_slot('sandbox')
    brand = get_brand('eufy')
    try:
        old = hub.scoped_cache_key('category_source', sources.query_for(brand, 'US'), 'US',
            slot='sandbox', connector_id='monid', params={'brand': brand['id'], 'schema': 2})
        hub.cache_put(store, old, '', 'monid', metadata={'rows': [], 'schema': 2})
        monkeypatch.setattr(sources, 'resolve_secret', lambda _, key: 'fixture' if key == 'MONID_API_KEY' else '')
        calls = []
        async def source(*args):
            calls.append(True)
            return []
        monkeypatch.setattr(sources, '_monid', source)
        _, states = asyncio.run(sources.collect_brand_sources(brand, 'US', store, LiveBudget(store, .02)))
        assert calls == [True]
        assert next(s for s in states if s['provider'] == 'monid')['status'] == 'empty'
        _, repeated = asyncio.run(sources.collect_brand_sources(brand, 'US', store, LiveBudget(store, .02)))
        assert calls == [True]
        assert next(s for s in repeated if s['provider'] == 'monid')['status'] == 'cache_hit'
    finally:
        reset_current_slot(token)


def test_aggregate_cache_is_keyed_by_monid_contract(monkeypatch):
    from ad_growth import category_live as live
    options = live.LiveRequest.model_validate({'max_cost_usd': .05})
    current = live._cache_key(options, 'gemini-fixture')
    monkeypatch.setattr(live, 'MONID_CONTRACT', 'litescrape/google/ads/queryParams-v1')
    assert live._cache_key(options, 'gemini-fixture') != current


@pytest.mark.parametrize('failure', ['oversize', 'timeout', 'cancelled'])
def test_result_file_failure_preserves_already_settled_cost(store, monkeypatch, failure):
    async def fetch(url, **kwargs):
        if url.startswith('https://sfs.monid.ai/'):
            if failure == 'cancelled': raise asyncio.CancelledError
            if failure == 'timeout': raise TimeoutError('fixture timeout')
            raise ValueError('fixture size cap')
        return response(completed({'data': {'download_link': 'https://sfs.monid.ai/result'}}))
    monkeypatch.setattr(sources, 'safe_fetch_bytes', fetch)
    error = {'cancelled': asyncio.CancelledError, 'timeout': TimeoutError, 'oversize': ValueError}[failure]
    budget = LiveBudget(store, .02)
    with pytest.raises(error):
        asyncio.run(sources._monid(get_brand('eufy'), 'US', store, budget))
    assert budget.receipt()['total_cost_usd'] == .015
    assert budget.receipt()['requests'] == 1 and budget.receipt()['reserved_cost_usd'] == 0


def test_signed_result_url_is_redacted_from_httpx_logs(caplog):
    with caplog.at_level(logging.INFO, logger='httpx'):
        logging.getLogger('httpx').info('HTTP Request: %s %s "%s %d %s"', 'GET',
            'https://sfs.monid.ai/private-result?signature=fixture-secret', 'HTTP/1.1', 200, 'OK')
        logging.getLogger('httpx').info('HTTP Request: GET https://api.monid.ai/v1/run')
    assert 'fixture-secret' not in caplog.text and 'private-result' not in caplog.text
    assert 'redacted' in caplog.text and 'api.monid.ai/v1/run' in caplog.text
