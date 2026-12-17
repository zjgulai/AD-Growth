"""Live evidence pipeline regression using isolated provider doubles only."""
import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as app_module
from ad_growth import category_live as live, category_live_sources as sources, data_hub_store as hub
from ad_growth.category_corpus import get_brand
from ad_growth.category_live_budget import BudgetBlocked, LiveBudget
from ad_growth.storage import AdGrowthStore
from ad_growth.security import rate_limiter
from ad_growth.workspace_slots import set_current_slot, reset_current_slot


@pytest.fixture
def store(tmp_path, monkeypatch):
    store = AdGrowthStore(str(tmp_path / 'live.duckdb'))
    hub.update_policy(store, {'allow_monid_paid_wallet':True, 'max_cost_zero_lock':False,
                             'per_run_cap_usd':0.5, 'daily_workspace_cap_usd':5.0})
    monkeypatch.setenv('DATA_HUB_CACHE_DIR', str(tmp_path / 'cache'))
    monkeypatch.setattr(app_module, 'store', store)
    rate_limiter.reset()
    return store


def test_monid_current_contract_and_reported_bill(store, monkeypatch):
    seen=[]
    async def inspect(*args, **kwargs):
        assert args == ('serpapi', '/google/ads')
        return {'price':{'type':'PER_CALL','amount':{'value':.015,'currency':'USD'}},
                'input':{'queryParams':{'properties':{'q':{},'location':{}}}}}
    async def fetch(url, **kwargs):
        seen.append((url,kwargs))
        return json.dumps({'status':'COMPLETED','runId':'run-1','providerResponse':{'httpStatus':200},
            'billing':{'reportedCost':{'value':15000,'unit':'MICRO_DOLLAR','currency':'USD'}},
            'output':{'search_metadata':{'status':'Success'},'ads':[{'title':'wearable breast pump','description':'Portable pump details','link':'https://eufy.com/pump'}],
                      'organic_results':[{'title':'do not count','link':'https://eufy.com'}]}}).encode(),'application/json'
    monkeypatch.setattr(sources,'inspect_endpoint',inspect)
    monkeypatch.setattr(sources,'safe_fetch_bytes',fetch)
    monkeypatch.setattr(sources,'resolve_secret',lambda *_:'fixture-key')
    budget=LiveBudget(store,.05)
    rows=asyncio.run(sources._monid(get_brand('eufy'),'DE',store,budget))
    assert len(rows)==1 and rows[0]['source_type']=='paid_search_ad'
    assert rows[0]['active_status']=='verified_active' and rows[0]['days_active'] is None
    body=seen[0][1]['json_payload']
    assert body['provider']=='serpapi' and body['endpoint']=='/google/ads'
    assert 'timeout' not in body['input']['queryParams']
    assert rows[0]['body']=='Portable pump details'
    assert rows[0]['source_evidence']['upstream_provider']=='serpapi'
    assert body['input']['queryParams']['hl']=='de' and 'Berlin' in body['input']['queryParams']['location']
    assert 'Milchpumpe' in body['input']['queryParams']['q'] and 'camera' in body['input']['queryParams']['q']
    assert body['maxCost']==.015
    assert budget.receipt()['reported_cost_usd']==.015


def test_unverified_monid_quote_never_dispatches_paid_call(store, monkeypatch):
    async def inspect(*args,**kwargs):return {'price':{'type':'PER_RESULT','amount':{'value':.001,'currency':'USD'}}}
    monkeypatch.setattr(sources,'inspect_endpoint',inspect)
    monkeypatch.setattr(sources,'safe_fetch_bytes',lambda *a,**k:pytest.fail('paid call'))
    with pytest.raises(ValueError,match='quote'):
        asyncio.run(sources._monid(get_brand('eufy'),'US',store,LiveBudget(store,.05)))
    assert hub.spend_today_usd(store)==0


def test_landing_ssrf_rejection_preserves_unknown(monkeypatch):
    rows=[{'lp_url':'http://169.254.0.23/latest','source_evidence':{}}]
    def reject(url):raise ValueError('blocked')
    monkeypatch.setattr(sources,'validate_public_http_url',reject)
    monkeypatch.setattr(sources,'safe_fetch_bytes',lambda *a,**k:pytest.fail('private fetch'))
    asyncio.run(sources.fetch_landing_evidence(rows))
    assert rows[0]['lp_fetch_status']=='blocked' and rows[0]['lp_text']==''


def test_live_failure_never_fills_synthetic_rows(store, monkeypatch):
    monkeypatch.setattr(live,'resolve_live_llm_key',lambda *_:'')
    async def collect(*args):return [],[{'provider':'exa','status':'failed'}]
    monkeypatch.setattr(live,'collect_brand_sources',collect)
    frames=asyncio.run(_collect(live.LiveRequest(),store))
    assert frames[-1]['type']=='error'
    assert not any(f['type']=='batch' for f in frames)
    assert all(f['data_source_mode']=='live_provider' for f in frames)


async def _collect(options,store):
    return [frame async for frame in live.stream_live(options,store)]


def test_live_shared_service_slot_cost_and_evidence(store, monkeypatch):
    monkeypatch.setattr(live,'resolve_live_llm_key',lambda *_:'')
    async def collect(brand,locale,store,budget):
        async def op():return {'cost_usd':.003}
        await budget.call('test_exa',.004,op)
        row=sources._row(brand,locale,'exa','brand_page','item1','wearable pump','source text','https://eufy.com')
        return [row],[{'provider':'exa','status':'complete','count':1}]
    async def no_landing(*args,**kwargs):pass
    monkeypatch.setattr(live,'collect_brand_sources',collect)
    monkeypatch.setattr(live,'fetch_landing_evidence',no_landing)
    token=set_current_slot('sandbox')
    try:frames=asyncio.run(_collect(live.LiveRequest(),store))
    finally:reset_current_slot(token)
    done=frames[-1]
    assert done['type']=='complete' and done['status']=='partial'
    assert done['workspace_slot']=='sandbox' and done['processed_ads']==1
    assert done['classification']['model_calls']==0 and done['cost_receipt']['total_cost_usd']==.003
    item=next(f for f in frames if f['type']=='batch')['batch_items'][0]
    assert item['awareness_stage']=='UNKNOWN' and item['days_active'] is None
    assert item['lp_mismatch']['has_mismatch'] is None and item['data_source_mode']=='live_provider'


def test_live_post_auth_and_validation_before_calls(store,monkeypatch):
    client=TestClient(app_module.app)
    monkeypatch.setattr('ad_growth.category_blitz_router.get_current_user',lambda _: {'role':'guest'})
    assert client.post('/api/v5/category-blitz/live',json={}).status_code==403
    monkeypatch.setattr('ad_growth.category_blitz_router.get_current_user',lambda _: {'role':'admin'})
    for body in ({'max_cost_usd':0},{'max_cost_usd':True},{'locale':'JP'},{'brand_count':33}):
        assert client.post('/api/v5/category-blitz/live',json=body).status_code==422
    assert hub.spend_today_usd(store)==0


def test_live_cancellation_cleans_provider_tasks(store,monkeypatch):
    monkeypatch.setattr(sources,'resolve_secret',lambda *_:'fixture')
    cancelled=[]
    async def waiting(*args):
        try:await asyncio.Event().wait()
        finally:cancelled.append(1)
    monkeypatch.setattr(sources,'_exa',waiting)
    monkeypatch.setattr(sources,'_monid',waiting)
    monkeypatch.setattr(sources,'_tikhub',waiting)
    monkeypatch.setattr(sources,'_youtube',waiting)
    async def run():
        task=asyncio.create_task(sources.collect_brand_sources(get_brand('eufy'),'US',store,LiveBudget(store,.05)))
        await asyncio.sleep(.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
        assert len(cancelled)==5
    asyncio.run(run())


def test_estimated_cost_is_not_promoted_to_vendor_report(store):
    budget=LiveBudget(store,.05)
    async def operation():return {'usage':{'prompt_tokens':100}}
    asyncio.run(budget.call('gemini',.01,operation,kind='llm',cost_reader=lambda _: {'cost_usd':.002,'is_estimate':True}))
    receipt=budget.receipt()
    assert receipt['llm_cost_usd']==.002 and receipt['reported_cost_usd']==0
    assert receipt['has_estimates'] and receipt['breakdown'][0]['reported_cost_usd'] is None


def test_failed_ledger_keeps_global_reservation(store,monkeypatch):
    from ad_growth import data_router_budget as reservations
    original=hub.save_ledger_entry
    monkeypatch.setattr(hub,'save_ledger_entry',lambda *a,**k:(_ for _ in ()).throw(OSError('offline')))
    budget=LiveBudget(store,.01)
    async def operation():return {'cost_usd':.01}
    try:
        with pytest.raises(OSError):asyncio.run(budget.call('exa',.01,operation))
        assert budget.receipt()['ledger_failed']
        monkeypatch.setattr(hub,'save_ledger_entry',original)
        hub.update_policy(store,{'daily_workspace_cap_usd':.01})
        with pytest.raises(BudgetBlocked):asyncio.run(LiveBudget(store,.01).call('other',.01,operation))
    finally:
        root=str(store.root_db_path)
        for token,(path,_) in list(reservations._PAID_RESERVATIONS.items()):
            if path==root:reservations.release_paid_daily_budget(token)


def test_source_cache_prevents_repeat_spend_and_isolates_slot(store,monkeypatch):
    calls=[]
    monkeypatch.setattr(sources,'resolve_secret',lambda *_:'fixture')
    async def sample(brand,locale,store,budget,*args):
        calls.append(brand['id'])
        async def op():return {'cost_usd':.001}
        await budget.call('source',.001,op)
        return [sources._row(brand,locale,'fixture','brand_page',str(len(calls)),'pump','text','https://eufy.com')]
    for name in ('_exa','_monid','_tikhub','_youtube'):monkeypatch.setattr(sources,name,sample)
    brand=get_brand('eufy')
    first=asyncio.run(sources.collect_brand_sources(brand,'US',store,LiveBudget(store,.05)))
    count=len(calls)
    second_budget=LiveBudget(store,.05)
    second=asyncio.run(sources.collect_brand_sources(brand,'US',store,second_budget))
    assert count==5 and len(calls)==5 and len(first[0])==len(second[0])
    assert all(s['status']=='cache_hit' for s in second[1])
    assert second_budget.receipt()['total_cost_usd']==0
    token=set_current_slot('eu_main')
    try:asyncio.run(sources.collect_brand_sources(brand,'US',store,LiveBudget(store,.05)))
    finally:reset_current_slot(token)
    assert len(calls)==10


def test_tikhub_preserves_ad_and_video_provenance(store,monkeypatch):
    seen=[]
    async def fetch(url,**kwargs):
        seen.append(url)
        if 'search_ads' in url:
            data={'materials':[{'id':'123','ad_title':'pump ad','landing_page':'https://eufy.com'}]}
        elif 'get_general_search' in url:
            data={'videos':[{'video_id':'abcdefghijk','title':'pump review'}]}
        else:data={'description':'Full public review description with link https://eufy.com'}
        return json.dumps({'code':200,'data':data}).encode(),'application/json'
    monkeypatch.setattr(sources,'safe_fetch_bytes',fetch)
    monkeypatch.setattr(sources,'resolve_secret',lambda *_:'fixture')
    budget=LiveBudget(store,.05)
    ads=asyncio.run(sources._tikhub(get_brand('eufy'),'DE',store,budget))
    videos=asyncio.run(sources._youtube(get_brand('eufy'),'DE',store,budget))
    assert ads[0]['source_type']=='creative_center_ad' and ads[0]['active_status']=='unknown'
    assert videos[0]['source_type']=='review_video' and videos[0]['days_active'] is None
    assert 'Full public' in videos[0]['body']
    assert budget.receipt()['total_cost_usd']==.004 and budget.receipt()['has_estimates']
    assert len(seen)==3


def test_live_post_runs_actual_provider_and_gemini_pipeline(store,monkeypatch):
    from ad_growth import category_gemini as gemini
    from tests.test_category_gemini import classified, response
    monkeypatch.setattr(live,'resolve_live_llm_key',lambda *_:'fixture')
    monkeypatch.setattr(sources,'resolve_secret',lambda *_:'fixture')
    monkeypatch.setattr(gemini,'resolve_live_llm_key',lambda *_:'fixture')
    monkeypatch.setattr(gemini.settings,'proxy_base_url','https://proxy.example/v1')
    monkeypatch.setattr(gemini.settings,'classifier_model','gemini-fixture')
    async def inspect(*a,**k):return {'price':{'type':'PER_CALL','amount':{'value':.015,'currency':'USD'}},'input':{'queryParams':{'properties':{'q':{},'location':{}}}}}
    async def exa(*a,**k):return {'results':[{'title':'pump','url':'https://eufy.com','text':'pump details','extras_links':[]}], 'cost_receipt':{'details':{'total':.007}}}
    async def fetch(url,**kwargs):
        if 'monid' in url:
            payload={'status':'COMPLETED','providerResponse':{'httpStatus':200},'output':{'search_metadata':{'status':'Success'},'ads':[]},'billing':{'reportedCost':{'value':15000,'unit':'MICRO_DOLLAR','currency':'USD'}}}
        elif 'search_ads' in url:payload={'code':200,'data':{'materials':[]}}
        else:payload={'code':200,'data':{'videos':[]}}
        return json.dumps(payload).encode(),'application/json'
    async def model_fetch(url,**kwargs):
        inputs=json.loads(kwargs['json_payload']['messages'][1]['content'])['items']
        return response([classified(row['ad_id']) for row in inputs])
    monkeypatch.setattr(sources,'inspect_endpoint',inspect)
    monkeypatch.setattr(sources,'search_editorial_and_affiliate_pages',exa)
    monkeypatch.setattr(sources,'safe_fetch_bytes',fetch)
    monkeypatch.setattr(gemini,'safe_fetch_bytes',model_fetch)
    result=TestClient(app_module.app).post('/api/v5/category-blitz/live',json={'brand_count':1,'classifier':'gemini','max_cost_usd':.05},headers={'X-ADG-Workspace':'sandbox'})
    assert result.status_code==200
    frames=[json.loads(line[6:]) for line in result.text.splitlines() if line.startswith('data: ')]
    done=frames[-1]
    assert done['type']=='complete' and done['status']=='complete'
    assert done['classification']['model_calls']==1 and done['classification']['input_tokens']==100
    assert done['cost_receipt']['llm_cost_usd']>0 and done['cost_receipt']['has_estimates']
    assert done['active_ads_verified']==0 and done['workspace_slot']=='sandbox'
    rows=[row for f in frames if f['type']=='batch' for row in f['batch_items']]
    assert rows and all(row['classifier_mode']=='gemini_json' for row in rows)
    assert all(row['lp_mismatch']['has_mismatch'] is None for row in rows)


def test_live_heartbeat_keeps_request_alive_and_close_cancels_source():
    from ad_growth.category_blitz_router import live_events
    closed=[]
    async def frames():
        try:
            await asyncio.Event().wait()
            yield {'type':'complete'}
        finally:closed.append(True)
    async def run():
        events=live_events(frames(),heartbeat_sec=.01)
        assert await anext(events)==': keepalive\n\n'
        await events.aclose()
        assert closed==[True]
    asyncio.run(run())


def test_monid_pending_deadline_stops_polling_and_keeps_budget(store, monkeypatch):
    calls=[]
    ticks=iter([0, 1, 46])
    monkeypatch.setattr(sources,'monotonic',lambda: next(ticks))
    monkeypatch.setattr(sources,'resolve_secret',lambda *_:'fixture')
    async def inspect(*args,**kwargs):
        assert args == ('serpapi', '/google/ads')
        return {'price':{'type':'PER_CALL','amount':{'value':.015,'currency':'USD'}},
                'input':{'queryParams':{'properties':{'q':{},'location':{}}}}}
    async def fetch(url,**kwargs):
        calls.append(url)
        return json.dumps({'status':'RUNNING','runId':'pending-fixture'}).encode(),'application/json'
    async def no_wait(*args):pass
    monkeypatch.setattr(sources,'inspect_endpoint',inspect)
    monkeypatch.setattr(sources,'safe_fetch_bytes',fetch)
    monkeypatch.setattr(sources.asyncio,'sleep',no_wait)
    budget=LiveBudget(store,.05)
    with pytest.raises(TimeoutError,match='monid_deadline'):
        asyncio.run(sources._monid(get_brand('eufy'),'US',store,budget))
    assert len(calls)==2 and calls[1].endswith('/v1/runs/pending-fixture')
    receipt=budget.receipt()
    assert receipt['unconfirmed_cost_usd']==.015
    assert receipt['breakdown'][0]['status']=='FAILED' and receipt['reserved_cost_usd']==0


def test_bounded_live_selection_preserves_each_available_source(store, monkeypatch):
    monkeypatch.setattr(live, 'resolve_live_llm_key', lambda *_: 'fixture')
    async def collect(brand, locale, store, budget):
        rows = [sources._row(brand, locale, kind, kind, str(i), 'source', 'text',
                            'https://example.invalid/evidence')
                for kind in ('brand_page', 'editorial_page', 'paid_search_ad', 'creative_center_ad', 'review_video')
                for i in range(5)]
        return rows, [{'provider': 'fixture', 'status': 'complete'}]
    async def no_landing(*args, **kwargs):
        pass
    async def classify(rows, *args):
        return rows, {'engine_mode': 'gemini_json', 'warnings': []}
    monkeypatch.setattr(live, 'collect_brand_sources', collect)
    monkeypatch.setattr(live, 'fetch_landing_evidence', no_landing)
    monkeypatch.setattr(live, 'classify_live_items', classify)
    frames = asyncio.run(_collect(live.LiveRequest.model_validate({'max_ads': 10}), store))
    rows = [row for frame in frames if frame['type'] == 'batch' for row in frame['batch_items']]
    from collections import Counter
    assert len(rows) == len({row['ad_id'] for row in rows}) == 10
    assert Counter(row['source_type'] for row in rows) == {
        'brand_page': 2, 'editorial_page': 2, 'paid_search_ad': 2,
        'creative_center_ad': 2, 'review_video': 2,
    }
