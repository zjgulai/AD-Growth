"""Button-triggered live collection orchestration; provider evidence never becomes synthetic ads."""
from __future__ import annotations

import asyncio
from collections import deque
import time
from typing import Any, AsyncGenerator, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ad_growth import data_hub_store as hub
from ad_growth.category_corpus import competitor_brands
from ad_growth.category_live_budget import LiveBudget
from ad_growth.category_gemini import classify_live_items
from ad_growth.category_live_sources import MONID_CONTRACT, collect_brand_sources, fetch_landing_evidence
from ad_growth.config import settings
from ad_growth.credential_vault import resolve_live_llm_key, credential_sources_map
from ad_growth.workspace_slots import current_slot


class LiveRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    mode: Literal['live_tri_key'] = 'live_tri_key'
    brand_count: int = Field(1, ge=1, le=32, strict=True)
    max_ads: int = Field(60, ge=1, le=640, strict=True)
    zone: Literal['all', 'breast_pump', 'nursing_bra', 'nursing_appliance'] = 'all'
    locale: Literal['US', 'UK', 'DE', 'FR'] = 'US'
    max_cost_usd: float = Field(0.05, gt=0, le=5, allow_inf_nan=False)
    classifier: Literal['auto', 'gemini'] = 'auto'

    @property
    def market(self) -> str:
        return 'NA' if self.locale == 'US' else 'EU'

    @model_validator(mode='before')
    @classmethod
    def valid_budget(cls, value: Any) -> Any:
        if isinstance(value, dict) and isinstance(value.get('max_cost_usd'), bool):
            raise ValueError('max_cost_usd must be numeric')
        return value


def _cache_key(options: LiveRequest, model: str) -> str:
    return hub.scoped_cache_key('category_live_v1', 'category', options.market or 'NA', slot=current_slot(),
        connector_id='tri_key_gemini', params={**options.model_dump(), 'model':model,
        'monid_contract':MONID_CONTRACT,
        'query_schema':2, 'selection_schema':2, 'input_price':settings.input_cost_per_1m, 'output_price':settings.output_cost_per_1m})


def readiness(store: Any) -> dict[str, Any]:
    sources = credential_sources_map(store)
    return {'providers': {name: sources[key] != 'unconfigured' for name, key in
            [('exa', 'EXA_API_KEY'), ('monid', 'MONID_API_KEY'), ('tikhub', 'TIKHUB_API_KEY')]},
            'gemini_configured': bool(resolve_live_llm_key(store)), 'model': settings.classifier_model,
            'button_triggered_only': True, 'gemini_required_for_classification': True}


def validate_live_request(options: LiveRequest, store: Any) -> None:
    from ad_growth.category_live_budget import BudgetBlocked
    policy = hub.get_policy(store)
    if policy['max_cost_zero_lock'] or not policy['allow_monid_paid_wallet']:
        raise BudgetBlocked('paid_wallet_disabled_or_zero_lock')
    if options.max_cost_usd > policy['per_run_cap_usd']:
        raise BudgetBlocked('per_run_cap_usd')
    if hub.spend_today_usd(store) >= policy['daily_workspace_cap_usd']:
        raise BudgetBlocked('daily_workspace_cap_usd')
    if options.classifier == 'gemini' and not resolve_live_llm_key(store):
        raise ValueError('Gemini credentials missing; configure PROXY_API_KEY and PROXY_BASE_URL')


def _select_evidence(rows: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    # A bounded request must not silently spend on later sources and then exclude all their evidence.
    unique = {row['ad_id']: row for row in rows}
    groups: dict[str, deque] = {}
    for row in unique.values():
        groups.setdefault(row.get('source_type', 'unknown'), deque()).append(row)
    selected = []
    while len(selected) < limit and any(groups.values()):
        for group in groups.values():
            if group and len(selected) < limit:
                selected.append(group.popleft())
    return selected


async def stream_live(options: LiveRequest, store: Any) -> AsyncGenerator[dict[str, Any], None]:
    validate_live_request(options, store)
    started = time.perf_counter()
    common = {'mode':'live_tri_key', 'data_source_mode':'live_provider', 'workspace_slot':current_slot(),
              'locale':options.locale, 'market':options.market, 'zone':options.zone}
    budget = LiveBudget(store, options.max_cost_usd)
    model_key = bool(resolve_live_llm_key(store))
    if options.classifier == 'gemini' and not model_key:
        raise ValueError('Gemini credentials missing; configure PROXY_API_KEY and PROXY_BASE_URL')
    model = settings.classifier_model if model_key else 'rules_no_key'
    cache_key = _cache_key(options, model)
    cached = hub.cache_get(store, cache_key)
    if cached and not cached['expired']:
        result = cached.get('metadata', {}).get('result')
        if isinstance(result, dict) and isinstance(result.get('items'), list):
            rows = result['items']
            yield {'type':'init', 'total_ads':len(rows), 'cached':True, **common}
            for index in range(0, len(rows), 32):
                yield {'type':'batch', 'batch_items':rows[index:index+32], 'processed_ads':min(index+32,len(rows)), **common}
            elapsed = time.perf_counter() - started
            yield {**result, 'items':None, 'type':'complete', 'cached':True,
                   'elapsed_sec':elapsed, 'ads_per_sec':len(rows)/max(elapsed,1e-6),
                   'original_cost_receipt':result['cost_receipt'], 'cost_receipt':budget.receipt(), **common}
            return
    targets = [b for b in competitor_brands() if options.zone in {'all',b['zone']} and options.market in b['markets']][:options.brand_count]
    attempted_brands = 0
    yield {'type':'init','total_ads':None,'target_brands':len(targets),
           'classifier_mode':model,'max_cost_usd':options.max_cost_usd, **common}
    rows: list[dict[str, Any]] = []
    statuses: list[dict[str, Any]] = []
    warnings: list[str] = []
    model_info: dict[str, Any] = {}
    try:
        # Reserve calls individually; never schedule the entire category beyond the caller's budget.
        for brand in targets:
            if model_key and budget.receipt()['total_cost_usd'] > options.max_cost_usd * .65:
                warnings.append('COLLECTION_STOPPED_TO_PRESERVE_MODEL_BUDGET')
                break
            attempted_brands += 1
            acquired, receipts = await collect_brand_sources(brand, options.locale or 'US', store, budget)
            statuses.extend(receipts)
            rows.extend(acquired)
            rows = _select_evidence(rows, options.max_ads)
            yield {'type':'progress','phase':'collection','collected_items':len(rows),
                   'provider_statuses':receipts,'cost_receipt':budget.receipt(), **common}
            if len(rows) >= options.max_ads or budget.receipt()['total_cost_usd'] >= options.max_cost_usd:
                break
        if not rows:
            yield {'type':'error','error':'未获取可用来源；请查看供应商回执，未填充演练数据',
                   'provider_statuses':statuses,'cost_receipt':budget.receipt(), **common}
            return
        await fetch_landing_evidence(rows, max_pages=3)
        rows, model_info = await classify_live_items(rows, store, budget)
        warnings.extend(model_info.get('warnings', []))
        for index in range(0, len(rows), 32):
            yield {'type':'batch','batch_items':rows[index:index+32],
                   'processed_ads':min(index+32,len(rows)),'total_ads':len(rows), **common}
        elapsed = time.perf_counter() - started
        partial = (attempted_brands < len(targets) or budget.receipt()['over_budget'] or
                   any(s['status'] not in {'complete','empty','cache_hit'} for s in statuses) or model_info.get('engine_mode') != 'gemini_json')
        result = {'type':'complete','status':'partial' if partial else 'complete','processed_ads':len(rows),
                  'total_ads':len(rows),'covered_brands':len({r['brand'] for r in rows}),
                  'requested_brands':len(targets),'elapsed_sec':elapsed,'ads_per_sec':len(rows)/max(elapsed,1e-6),
                  'cost_receipt':budget.receipt(),'provider_statuses':statuses,'classification':model_info,
                  'warnings':warnings,'cached':False,'active_ads_verified':sum(r.get('active_status')=='verified_active' for r in rows), **common}
        if not partial:
            hub.cache_put(store, cache_key, '', 'tri_key_gemini', ttl_days=hub.get_policy(store)['cache_ttl_days'],
                          metadata={'result':{**result,'items':rows}})
        yield result
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        yield {'type':'error','error':f'实时处理未完成（{type(exc).__name__}）',
               'processed_ads':0,'provider_statuses':statuses,'cost_receipt':budget.receipt(), **common}


async def run_live(options: LiveRequest, store: Any) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    terminal: dict[str, Any] = {}
    async for frame in stream_live(options, store):
        if frame['type'] == 'batch': items.extend(frame['batch_items'])
        terminal = frame
    return {**terminal,'items':items}
