"""Verified provider contracts for live evidence; never infer active runtime from creation dates."""
from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import json
import logging
import math
import re
from time import monotonic
from typing import Any
from urllib.parse import urlencode, urlsplit

from bs4 import BeautifulSoup

from ad_growth import data_hub_store as hub
from ad_growth.workspace_slots import current_slot
from ad_growth.category_registry import COMPETITOR_REGISTRY, MOMCOZY_ANCHOR
from ad_growth.category_live_budget import BudgetBlocked
from ad_growth.category_queries import LOCALES, regional_clusters
from ad_growth.credential_vault import resolve_secret
from ad_growth.exa_client import search_editorial_and_affiliate_pages
from ad_growth.monid_client import inspect_endpoint
from ad_growth.security import safe_fetch_bytes, validate_public_http_url

MONID_CONTRACT = 'serpapi/google/ads/queryParams-v2'
MONID_PRICE_CAP_USD = .015


class _MonidFileLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = re.sub(r'https://sfs\.monid\.ai[^\s\"\']*',
                          'https://sfs.monid.ai/[redacted]', message, flags=re.IGNORECASE)
        if redacted != message:
            record.msg, record.args = redacted, ()
        return True


# httpx logs full URLs at INFO; signed result links grant access without the API key.
logging.getLogger('httpx').addFilter(_MonidFileLogFilter())

LOCATIONS = {'US':('Austin, Texas, United States','en','US'), 'UK':('London, England, United Kingdom','en','GB'),
             'DE':('Berlin, Germany','de','DE'), 'FR':('Paris, France','fr','FR')}


def query_for(brand: dict[str, Any], locale: str) -> str:
    local = LOCALES[locale][brand['battleground']][0]
    negatives = ' '.join('-"'+term+'"' for term in brand['negative_terms'])
    return f"{brand['search_anchor']} {local} {negatives}"[:190]


def _money(value: Any) -> float | None:
    if isinstance(value, bool): return None
    try: number = float(value)
    except (ValueError, TypeError): return None
    return number if math.isfinite(number) and number >= 0 else None


def _bill(payload: dict[str, Any]) -> float | None:
    cost = (payload.get('billing') or {}).get('reportedCost') or {}
    rate = {'MICRO_DOLLAR':1e-6,'CENT':0.01,'DOLLAR':1}.get(str(cost.get('unit')))
    value = _money(cost.get('value'))
    if rate is not None and value is not None and cost.get('currency') == 'USD':
        return value * rate
    cost = payload.get('cost') or {}
    return _money(cost.get('value')) if isinstance(cost, dict) and cost.get('currency') == 'USD' else None


def _row(brand: dict[str, Any], locale: str, provider: str, source_type: str,
         identity: str, title: str, body: str, url: str, lp_url: str = '') -> dict[str, Any]:
    digest = hashlib.sha256((provider+'|'+identity+'|'+brand['id']).encode()).hexdigest()[:20]
    return {'ad_id':provider+'-'+digest,'brand':brand['name'],'brand_id':brand['brand_id'],
            'zone':brand['zone'],'priority':brand['priority'],'market':'NA' if locale=='US' else 'EU','locale':locale,
            'headline':str(title)[:300], 'body':str(body)[:2000],'source_url':url,'source_type':source_type,
            'source_evidence':{'provider':provider,'source_id':identity,'fetched_at':dt.datetime.now(dt.timezone.utc).isoformat()},
            'brand_match_status':'query_target_unverified', 'active_status':'unknown','days_active':None,'is_evergreen':False,'lp_url':lp_url,
            'lp_fetch_status':'not_fetched','lp_text':'','data_source_mode':'live_provider'}


def _safe_link(raw: Any) -> str:
    text = str(raw or '')[:2048]
    try:
        p=urlsplit(text)
        return text if (p.scheme in {'http','https'} and p.hostname and len(str(raw or '')) <= 2048
                        and not p.username and not p.password) else ''
    except ValueError: return ''


def _editorial_exclusions() -> list[str]:
    clusters = [MOMCOZY_ANCHOR['primary_domain'], *MOMCOZY_ANCHOR['eu_domains']]
    for brand in COMPETITOR_REGISTRY.values():
        clusters.extend([brand['primary_domain'], *brand['eu_domains']])
    return sorted({urlsplit('https://' + cluster).hostname for cluster in clusters})


async def _exa(brand: dict[str, Any], locale: str, store: Any, budget: Any, editorial: bool) -> list[dict[str, Any]]:
    kwargs: dict[str, Any] = {'exclude_domains':_editorial_exclusions(),
              'start_published_date':(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=90)).isoformat()} if editorial else {
              'include_domains':list(dict.fromkeys(urlsplit('https://'+s).hostname for s in
                  (brand['domain'],*regional_clusters(brand['brand_id'],locale))))}
    query = query_for(brand,locale) + (' review comparison' if editorial else '')
    async def run():
        return await search_editorial_and_affiliate_pages(query,num_results=5,store=store,**kwargs)
    def cost(res):
        return _money((res.get('cost_receipt',{}).get('details') or {}).get('total'))
    result = await budget.call('exa_editorial' if editorial else 'exa_landing',.007,run,cost_reader=cost)
    rows=[]
    for item in result['results']:
        if not isinstance(item, dict): continue
        url=_safe_link(item.get('url'))
        if not url: continue
        host=urlsplit(url).hostname or ''
        if editorial and any(host == domain or host.endswith('.'+domain) for domain in _editorial_exclusions()): continue
        text=' '.join(item.get('highlights') or []) or item.get('text','')
        # Retrieval is evidence of a page, not evidence of an active paid ad.
        row=_row(brand,locale,'exa','editorial_page' if editorial else 'brand_page',url,
                 item.get('title',''),text,url)
        row['source_evidence']['outbound_links']=[u for u in map(_safe_link,item.get('extras_links') or []) if u][:25]
        rows.append(row)
    return rows


async def _monid_output(output: Any) -> dict[str, Any]:
    if isinstance(output, dict) and 'data' in output:
        output = output['data']
    if isinstance(output, dict) and 'download_link' in output:
        link = _safe_link(output['download_link'])
        parsed = urlsplit(link)
        if (parsed.scheme != 'https' or parsed.hostname != 'sfs.monid.ai'
                or parsed.port not in {None, 443} or parsed.fragment
                or any(ord(c) <= 32 or c == '\\' for c in link)):
            raise ValueError('monid_result_url_invalid')
        # Signed result files carry their own authorization; never forward the gateway key.
        raw, content_type = await safe_fetch_bytes(link, headers={'User-Agent':'CategoryEvidence/1.0'},
            timeout_sec=15, max_bytes=3000000, max_redirects=0)
        if 'json' not in content_type: raise ValueError('monid_result_not_json')
        output = json.loads(raw)
    if not isinstance(output, dict): raise ValueError('monid_output_invalid')
    metadata = output.get('search_metadata')
    if not isinstance(metadata, dict) or metadata.get('status') != 'Success' or output.get('error'):
        raise ValueError('monid_search_not_successful')
    if not isinstance(output.get('ads', []), list): raise ValueError('monid_ads_invalid')
    return output


async def _monid(brand: dict[str, Any], locale: str, store: Any, budget: Any) -> list[dict[str, Any]]:
    quote = await inspect_endpoint('serpapi','/google/ads',store=store)
    price = quote.get('price') or {}; amount=price.get('amount') or {}
    ceiling=_money(amount.get('value'))
    if price.get('type')!='PER_CALL' or amount.get('currency')!='USD' or not ceiling or ceiling>MONID_PRICE_CAP_USD:
        raise ValueError('unverified_monid_quote')
    schema=(quote.get('input') or {}).get('queryParams') or {}
    if not {'q','location'} <= set(schema.get('properties',{})):
        raise ValueError('unverified_monid_schema')
    location,language,_=LOCATIONS[locale]
    headers={'Authorization':'Bearer '+resolve_secret(store,'MONID_API_KEY'),'Content-Type':'application/json'}
    payload={'provider':'serpapi','endpoint':'/google/ads','maxCost':ceiling,
             'input':{'queryParams':{'q':query_for(brand,locale),'location':location,'hl':language,'device':'desktop'}}}
    async def run():
        deadline = monotonic() + 45
        raw,_=await safe_fetch_bytes('https://api.monid.ai/v1/run',headers=headers,method='POST',json_payload=payload,
                                    timeout_sec=35,max_bytes=3000000,max_redirects=0)
        data=json.loads(raw)
        for _ in range(20):
            if data.get('status') not in {'READY','RUNNING','STOPPING'}: break
            if monotonic() >= deadline: raise TimeoutError('monid_deadline')
            identity=str(data.get('runId') or '')
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,160}',identity): raise ValueError('invalid_monid_run_id')
            await asyncio.sleep(1)
            raw,_=await safe_fetch_bytes('https://api.monid.ai/v1/runs/'+identity,headers=headers,
                                        timeout_sec=5,max_bytes=3000000,max_redirects=0)
            data=json.loads(raw)
        return data
    data=await budget.call('monid_paid_serp',ceiling,run,cost_reader=_bill)
    status=(data.get('providerResponse') or {}).get('httpStatus')
    if data.get('status')!='COMPLETED' or type(status) is not int or not 200<=status<300:
        raise ValueError('monid_not_completed')
    output=await _monid_output(data.get('output'))
    rows=[]
    for item in output.get('ads') or []:
        if not isinstance(item,dict): continue
        url=_safe_link(item.get('link')); title=str(item.get('title') or '')
        if not url or not title: continue
        row=_row(brand,locale,'monid','paid_search_ad',url+'|'+title,title,item.get('description') or item.get('snippet',''),url,url)
        row['active_status']='verified_active'
        row['source_evidence'].update({'query':payload['input']['queryParams']['q'],'location':location,
                                       'run_id':data.get('runId'),'upstream_provider':'serpapi'})
        rows.append(row)
    return rows


async def _tikhub(brand: dict[str, Any], locale: str, store: Any, budget: Any) -> list[dict[str, Any]]:
    headers={'Authorization':'Bearer '+resolve_secret(store,'TIKHUB_API_KEY'),'Content-Type':'application/json'}
    query=f"{brand['search_anchor']} {LOCALES[locale][brand['battleground']][0]}"[:190]
    async def ads():
        raw,_=await safe_fetch_bytes('https://api.tikhub.io/api/v1/tiktok/ads/search_ads',headers=headers,method='POST',
            json_payload={'keyword':query,'period':180,'page':1,'limit':10,'order_by':'for_you','country_code':LOCATIONS[locale][2]},
            timeout_sec=25,max_bytes=3000000,max_redirects=0)
        return json.loads(raw)
    data=await budget.call('tikhub_creative_center',.001,ads,cost_reader=lambda _:None)
    if data.get('code')!=200: raise ValueError('tikhub_rejected')
    content=data.get('data') or {}
    if isinstance(content,dict) and isinstance(content.get('data'),dict):content=content['data']
    if not isinstance(content,dict): raise ValueError('tikhub_invalid_response')
    rows=[]
    for item in content.get('materials') or []:
        if not isinstance(item, dict): continue
        identity=str(item.get('id') or item.get('ads_id') or '')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,120}', identity): continue
        title=item.get('ad_title') or item.get('title') or item.get('desc') or ''
        lp=_safe_link(item.get('landing_page') or (item.get('ads_info') or {}).get('landing_page'))
        row=_row(brand,locale,'tikhub','creative_center_ad',identity,title,item.get('desc',''),
                 'https://ads.tiktok.com/business/creativecenter/topads/'+identity,lp)
        row['source_evidence']['active_runtime_verified']=False
        rows.append(row)
    return rows


async def _youtube(brand: dict[str, Any], locale: str, store: Any, budget: Any) -> list[dict[str, Any]]:
    headers={'Authorization':'Bearer '+resolve_secret(store,'TIKHUB_API_KEY')}
    query=f"{brand['search_anchor']} {LOCALES[locale][brand['battleground']][0]}"
    rows=[]
    async def youtube():
        params=urlencode({'keyword':query[:200],'type':'video','sort_by':'relevance'})
        raw,_=await safe_fetch_bytes('https://api.tikhub.io/api/v1/youtube/web_v2/get_general_search_v2?'+params,
                                    headers=headers,timeout_sec=25,max_bytes=3000000,max_redirects=0)
        return json.loads(raw)
    data=await budget.call('tikhub_youtube',.002,youtube,cost_reader=lambda _:None)
    if data.get('code')!=200: raise ValueError('tikhub_youtube_rejected')
    content=data.get('data') or {}; videos=content.get('videos') if isinstance(content,dict) else None
    if not isinstance(videos,list): raise ValueError('tikhub_youtube_schema_unknown')
    for item in videos[:5]:
        if not isinstance(item, dict): continue
        identity=str(item.get('video_id') or item.get('id') or '')
        if not re.fullmatch(r'[A-Za-z0-9_-]{11}',identity): continue
        row=_row(brand,locale,'tikhub_youtube','review_video',identity,item.get('title',''),
                 item.get('description',''),'https://www.youtube.com/watch?v='+identity)
        if not rows:
            async def detail():
                raw,_=await safe_fetch_bytes('https://api.tikhub.io/api/v1/youtube/web_v2/get_video_info_v2?'+urlencode({'video_id':identity,'need_format':'true'}),
                                            headers=headers,timeout_sec=15,max_bytes=3000000,max_redirects=0)
                return json.loads(raw)
            try:
                info=await budget.call('tikhub_youtube_description',.001,detail,cost_reader=lambda _:None)
                if info.get('code')!=200:raise ValueError('tikhub_detail_rejected')
                video=info.get('data') or {}
                row['body']=str(video.get('description') or row['body'])[:3000]
                row['source_evidence']['description_status']='fetched'
            except Exception:
                # Keep search evidence even when the separately billed detail request fails.
                row['source_evidence']['description_status']='unavailable'
        rows.append(row)
    return rows


async def collect_brand_sources(brand: dict[str, Any], locale: str, store: Any, budget: Any) -> tuple[list[dict],list[dict]]:
    sources=[('exa','EXA_API_KEY',lambda:_exa(brand,locale,store,budget,False)),
             ('exa_editorial','EXA_API_KEY',lambda:_exa(brand,locale,store,budget,True)),
             ('monid','MONID_API_KEY',lambda:_monid(brand,locale,store,budget)),
             ('tikhub','TIKHUB_API_KEY',lambda:_tikhub(brand,locale,store,budget)),
             ('tikhub_youtube','TIKHUB_API_KEY',lambda:_youtube(brand,locale,store,budget))]
    async def collect(name,key,operation):
        if not resolve_secret(store,key): return [],{'provider':name,'brand':brand['name'],'status':'missing_key'}
        params={'brand':brand['id'],'schema':2}
        if name == 'monid': params['contract'] = MONID_CONTRACT
        cache_key=hub.scoped_cache_key('category_source',query_for(brand,locale),locale,slot=current_slot(),
                                      connector_id=name,params=params)
        cached=hub.cache_get(store,cache_key)
        if cached and not cached['expired']:
            rows=cached.get('metadata',{}).get('rows')
            if isinstance(rows,list) and cached.get('metadata',{}).get('schema') == 2:
                return rows,{'provider':name,'brand':brand['name'],'status':'cache_hit','count':len(rows),'cached_at':cached['created_at']}
        try:
            rows=await operation()
            incomplete = any(row.get('source_evidence',{}).get('description_status') == 'unavailable' for row in rows)
            if not incomplete:
                hub.cache_put(store,cache_key,'',name,ttl_days=hub.get_policy(store)['cache_ttl_days'],metadata={'rows':rows,'schema':2})
            return rows,{'provider':name,'brand':brand['name'],'status':'partial' if incomplete else ('complete' if rows else 'empty'),'count':len(rows)}
        except BudgetBlocked:
            return [],{'provider':name,'brand':brand['name'],'status':'budget_blocked'}
        except Exception as exc:
            return [],{'provider':name,'brand':brand['name'],'status':'failed','error':type(exc).__name__}
    tasks=[asyncio.create_task(collect(*source)) for source in sources]
    try:
        results=await asyncio.gather(*tasks)
        return [r for rows,_ in results for r in rows],[state for _,state in results]
    finally:
        for task in tasks:
            if not task.done():task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)


async def fetch_landing_evidence(rows: list[dict[str, Any]], max_pages: int = 3) -> None:
    fetched=0
    for row in rows:
        url=row.get('lp_url')
        if not url or fetched>=max_pages:continue
        fetched+=1
        try:
            await asyncio.to_thread(validate_public_http_url,url)
            raw,content_type=await safe_fetch_bytes(url,headers={'User-Agent':'CategoryEvidence/1.0'},timeout_sec=8,max_bytes=262144,max_redirects=3)
            if 'html' not in content_type and 'text' not in content_type:raise ValueError('non_text_page')
            soup=BeautifulSoup(raw,'html.parser')
            for node in soup(['script','style','noscript']):node.decompose()
            row['lp_text']=soup.get_text(' ',strip=True)[:4000]
            row['lp_fetch_status']='ok' if row['lp_text'] else 'empty'
            row['source_evidence']['lp_scope']='bounded_page_text_not_rendered_first_screen'
        except Exception as exc:
            row['lp_fetch_status']='blocked' if isinstance(exc,ValueError) else 'failed'
            row['lp_text']=''
