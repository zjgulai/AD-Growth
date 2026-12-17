"""Run the actual browser module against isolated DOM and stream doubles in Node."""
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "static/category_blitz.js"

HARNESS = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync(process.argv[1], 'utf8');
const flush = async () => { for (let i = 0; i < 4; i++) await new Promise(setImmediate); };
class Element {
  constructor(tag) { this.tagName = tag; this.children = []; this.dataset = {}; this.listeners = {}; this.className = ''; this.attributes = {}; this._text = ''; this._value = undefined; this.disabled = false; }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  set value(value) { this._value = String(value); }
  get value() { return this._value ?? (this.tagName === 'select' ? this.children[0]?.value : ''); }
  append(...nodes) { nodes.forEach(node => { node.parentElement = this; }); this.children.push(...nodes); }
  get previousElementSibling() { const items = this.parentElement?.children || []; return items[items.indexOf(this) - 1]; }
  replaceChildren(...nodes) { this._text = ''; this.children = nodes; }
  setAttribute(key, value) { this.attributes[key] = String(value); }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  async fire(type) { for (const fn of this.listeners[type] || []) await fn({ target: this }); }
  get classList() { return { toggle: (key, active) => { const values = new Set(this.className.split(' ').filter(Boolean)); active ? values.add(key) : values.delete(key); this.className = [...values].join(' '); } }; }
}
function walk(root) { return [root, ...root.children.flatMap(walk)]; }
function reader() {
  const queue = []; let pending;
  return {
    cancelled: 0, released: 0,
    read() { return queue.length ? Promise.resolve(queue.shift()) : new Promise(resolve => { pending = resolve; }); },
    push(value) { if (pending) { const resolve = pending; pending = null; resolve(value); } else queue.push(value); },
    cancel() { this.cancelled++; this.push({ done: true }); return Promise.resolve(); },
    releaseLock() { this.released++; },
  };
}
function responseFor(stream) {
  return { ok: true, headers: { get: () => 'text/event-stream; charset=utf-8' }, body: { getReader: () => stream, cancel: () => stream.cancel() } };
}
function emit(stream, frames, chunked = false) {
  const text = ': keepalive\r\n\r\n' + frames.map(frame => 'data: ' + JSON.stringify(frame) + '\r\n\r\n').join('');
  const data = new TextEncoder().encode(text);
  for (let i = 0, step = 0; i < data.length; step++) {
    const size = chunked ? [1, 2, 7, 31, 103][step % 5] : data.length;
    stream.push({ value: data.slice(i, i + size), done: false }); i += size;
  }
}
function receipt(cost = 0.018, estimates = true) {
  return { data_api_cost_usd: cost, llm_cost_usd: 0, total_cost_usd: cost, has_estimates: estimates,
    unconfirmed_cost_usd: estimates ? cost : 0, breakdown: [{ label: 'exa', cost_usd: cost, cost_basis: estimates ? 'estimated' : 'reported' }] };
}
function item(id = 'source-1', mode = 'live_provider', extra = {}) {
  return { ad_id: id, brand: '品牌0', data_source_mode: mode, zone: 'breast_pump', market: 'US', priority: 'P0',
    source_type: 'brand_page', source_url: 'https://example.invalid/evidence', headline: '实际原文', body: '<img src=x onerror=alert(1)>',
    active_status: 'unknown', days_active: null, is_evergreen: false, lp_fetch_status: 'not_fetched', lp_text: '',
    awareness_stage: 'UNKNOWN', hook_type: 'UNKNOWN', creative_format: null, offer_type: 'UNKNOWN', cta_type: 'UNKNOWN',
    classifier_mode: 'rules_no_key', classification_error: 'LLM_KEY_MISSING', lp_mismatch: { has_mismatch: null, mismatch_type: 'unknown' }, ...extra };
}
const initLive = { type: 'init', data_source_mode: 'live_provider', total_ads: null };
function complete(count = 1, extra = {}) {
  return { type: 'complete', status: 'partial', processed_ads: count, covered_brands: count ? 1 : 0,
    elapsed_sec: 2, ads_per_sec: count / 2, cost_receipt: receipt(), provider_statuses: [{ provider: 'monid', brand: '品牌0', status: 'missing_key' }],
    classification: { engine_mode: 'rules_no_key', model: 'gemini-fixture' }, warnings: ['LLM_KEY_MISSING'], cached: false, ...extra };
}
async function world(config = {}) {
  const mount = new Element('div'); mount.id = 'category-blitz-mount';
  const documentListeners = {}, timers = new Map(), calls = [], sources = [], streams = [], pendingResponses = [];
  const doc = { readyState: 'complete', activeElement: null, createElement: tag => new Element(tag),
    getElementById: id => walk(mount).find(node => node.id === id), addEventListener: (type, fn) => { (documentListeners[type] ||= []).push(fn); } };
  const registry = { data_source_mode: 'synthetic_corpus', supported_modes: ['turbo_corpus', 'live_tri_key'], brands: Array.from({ length: 32 }, (_, i) => ({ name: `品牌${i}` })), ...config.registry };
  const readiness = { providers: { exa: true, monid: false, tikhub: true }, gemini_configured: false, model: 'gemini-fixture', button_triggered_only: true, ...config.readiness };
  class EventSource {
    constructor(url) { this.url = url; this.closed = false; sources.push(this); }
    close() { this.closed = true; }
    send(frame) { this.onmessage({ data: JSON.stringify(frame) }); }
  }
  const ctx = { document: doc, workspaceSlot: 'sandbox', currentUserRole: config.role ?? 'operator', performance, console,
    URL, URLSearchParams, AbortController, TextDecoder, EventSource, closeDrawer() {}, activateSub03() {}, activateSub04() {}, openDrawer() {},
    setTimeout(fn) { const id = timers.size + 1; timers.set(id, fn); return id; }, clearTimeout(id) { timers.delete(id); }, setInterval: () => 1, clearInterval() {},
    async fetch(url, options = {}) {
      calls.push({ url, options });
      if (url.endsWith('/registry')) return { ok: true, json: async () => registry };
      if (url.endsWith('/readiness')) return { ok: true, json: async () => readiness };
      if (url.endsWith('/live')) {
        const stream = reader(); streams.push(stream);
        if (config.deferLive) return new Promise(resolve => pendingResponses.push(() => resolve(responseFor(stream))));
        return config.liveResponse || responseFor(stream);
      }
      if (url.endsWith('/steal-counter')) return { ok: false, json: async () => ({ detail: 'fixture denied' }) };
      throw Error('Unexpected network: ' + url);
    },
  };
  ctx.window = ctx; vm.createContext(ctx); vm.runInContext(source, ctx); await flush();
  const get = doc.getElementById, nodes = () => walk(mount);
  return { ctx, calls, sources, streams, pendingResponses, get, nodes,
    posts: () => calls.filter(call => call.options.method === 'POST'),
    async live() { get('blitz-mode').value = 'live_tri_key'; await get('blitz-mode').fire('change'); await flush(); },
    async start() { await ctx.startCategoryBlitz(); await flush(); },
    async dispatch(type) { for (const fn of documentListeners[type] || []) await fn(); await flush(); },
    paint() { const callbacks = [...timers.values()]; timers.clear(); callbacks.forEach(fn => fn()); },
  };
}
"""


def run_node(scenario: str) -> None:
    node = shutil.which("node")
    assert node, "Node is required for the UI runtime contract tests"
    script = HARNESS + "\n(async () => {\n" + scenario + "\n})().catch(error => { console.error(error); process.exitCode = 1; });"
    result = subprocess.run(
        [node, "-e", script, str(UI)], cwd=ROOT, text=True, capture_output=True, timeout=20,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_initialization_and_mode_change_never_collect() -> None:
    run_node(r"""
const w = await world();
assert.equal(w.posts().length, 0); assert.equal(w.sources.length, 0);
assert.equal(w.get('blitz-budget').value, '0.05'); assert.equal(w.get('blitz-budget').max, '5');
assert.equal(w.get('blitz-brand-count').value, '1'); assert.equal(w.get('blitz-budget').disabled, true);
assert.equal(w.nodes().filter(node => node.className === 'blitz-cell').length, 160);
await w.live();
assert.equal(w.get('blitz-start').textContent, '启动三键实时采集'); assert.equal(w.get('blitz-budget').disabled, false);
assert.match(w.get('blitz-disclosure').textContent, /实时来源证据.*非全量在投证明/);
assert.match(w.get('blitz-provider-status').textContent, /Gemini 未启用.*六维分类未知/);
assert.match(w.get('blitz-provider-status').textContent, /monid 缺少密钥/);
assert.equal(w.posts().length, 0); assert.equal(w.sources.length, 0);
""")


def test_demo_keeps_event_source_640_and_dom_caps() -> None:
    run_node(r"""
const w = await world(); await w.start(); const es = w.sources[0];
const params = new URL(es.url, 'https://example.invalid').searchParams;
assert.equal(params.get('mode'), 'turbo_corpus'); assert.equal(params.get('max_ads'), '640'); assert.equal(params.get('brand_count'), '32');
es.send({ type: 'init', data_source_mode: 'synthetic_corpus' });
es.send({ type: 'batch', batch_items: Array.from({ length: 640 }, (_, i) => item(`demo-${i}`, 'synthetic_corpus', { brand: `品牌${i % 32}`, awareness_stage: 'PROBLEM_AWARE' })) });
es.send(complete(640, { covered_brands: 32, cost_receipt: receipt(0, false) }));
assert.equal(es.closed, true); assert.match(w.get('blitz-status').textContent, /演练完成 · 640 条 · 32 品牌/);
assert.equal(w.nodes().filter(node => node.dataset.adId).length, 50);
assert.equal(w.nodes().filter(node => node.className === 'blitz-cell').length, 160);
assert.equal(w.posts().length, 0);
""")


def test_partial_sse_preserves_estimates_unknowns_and_safe_evidence() -> None:
    run_node(r"""
const w = await world(); await w.live(); await w.start();
const post = w.posts()[0], request = JSON.parse(post.options.body);
assert.deepEqual(request, { mode: 'live_tri_key', brand_count: 1, max_ads: 60, max_cost_usd: 0.05, zone: 'all', locale: 'US', classifier: 'auto' });
assert.equal(post.options.headers['X-ADG-Workspace'], 'sandbox'); assert.equal(post.options.credentials, 'same-origin');
const stream = w.streams[0];
emit(stream, [initLive, { type: 'progress', phase: 'collection', collected_items: 2, cost_receipt: receipt(), provider_statuses: [{ provider: 'exa', brand: '品牌0', status: 'complete' }] },
  { type: 'batch', batch_items: [item(), item('video', 'live_provider', { source_type: 'review_video', source_url: 'javascript:alert(1)', lp_text: '落地页原文', lp_fetch_status: 'ok', lp_mismatch: { has_mismatch: true, mismatch_type: 'claim_missing', ad_evidence_quote: '来源引文', lp_evidence_quote: '落地页引文' } })] }, complete(2)], true);
await flush();
assert.match(w.get('blitz-status').textContent, /部分完成/); assert.equal(w.get('blitz-status').className, 'pill warn');
assert.match(w.get('blitz-tele-cost').textContent, /含估算 \$0.0180.*待核对 \$0.0180/);
assert.match(w.get('blitz-tele-cost').title, /estimated/);
assert.match(w.get('blitz-provider-status').textContent, /exa.*完成/); assert.match(w.get('blitz-provider-status').textContent, /monid.*缺少密钥/);
assert.match(w.get('blitz-provider-status').textContent, /广告 0 · 网页 1 · 公开视频 1 · 认知阶段未核实 2/);
const rows = w.nodes().filter(node => node.dataset.adId);
assert.match(rows[0].textContent, /实际原文/); assert.match(rows[0].textContent, /<img src=x onerror=alert\(1\)>/);
assert.equal(w.nodes().filter(node => node.tagName === 'img').length, 0);
assert.match(rows[1].textContent, /来源引文/); assert.match(rows[1].textContent, /落地页引文/);
assert.ok(w.nodes().filter(node => node.className.includes('delivered')).every(node => !node.className.includes('ok')));
const links = w.nodes().filter(node => node.tagName === 'a'); assert.equal(links.length, 1);
assert.equal(links[0].href, 'https://example.invalid/evidence'); assert.match(links[0].rel, /noreferrer/);
const counters = w.nodes().filter(node => node.textContent === '请求反击草案'); assert.ok(counters.every(node => node.disabled));
await counters[0].fire('click'); assert.equal(w.posts().length, 1);
assert.ok(stream.cancelled >= 1); assert.equal(stream.released, 1); assert.equal(post.options.signal.aborted, true);
""")


def test_complete_cache_is_labelled_without_new_network() -> None:
    run_node(r"""
const w = await world(); await w.live(); await w.start();
emit(w.streams[0], [{ ...initLive, cached: true }, { type: 'batch', batch_items: [item('cached', 'live_provider', { classifier_mode: 'gemini_json', awareness_stage: 'PROBLEM_AWARE' })] },
  complete(1, { status: 'complete', cached: true, cost_receipt: receipt(0, false), classification: { engine_mode: 'gemini_json', model: 'gemini-fixture' }, warnings: [] })]);
await flush();
assert.equal(w.get('blitz-status').className, 'pill ok'); assert.match(w.get('blitz-provider-status').textContent, /缓存命中（非本次联网）/);
assert.match(w.get('blitz-provider-status').textContent, /Gemini 证据分类/); assert.doesNotMatch(w.get('blitz-tele-cost').textContent, /含估算/);
assert.equal(w.posts().length, 1);
""")


@pytest.mark.parametrize("terminal", ["error", "eof"])
def test_paid_error_or_eof_retains_last_receipt_without_retry(terminal: str) -> None:
    run_node(r"""
const w = await world(); await w.live(); await w.start(); const stream = w.streams[0];
emit(stream, [initLive, { type: 'progress', cost_receipt: receipt(0.031), provider_statuses: [{ provider: 'tikhub', status: 'failed' }] }, { type: 'batch', batch_items: [item()] }]);
await flush();
""" + ("emit(stream, [{ type: 'error', error: '供应商中断', cost_receipt: receipt(0.031) }]);" if terminal == "error" else "stream.push({ done: true });") + r"""
await flush();
assert.match(w.get('blitz-status').textContent, /未完成/); assert.equal(w.get('blitz-status').className, 'pill err');
assert.match(w.get('blitz-tele-cost').textContent, /\$0.0310/); assert.match(w.get('blitz-provider-status').textContent, /tikhub.*失败/);
assert.match(w.get('blitz-tele-ad').textContent, /1 条/); assert.equal(w.posts().length, 1);
assert.ok(stream.cancelled >= 1); assert.equal(stream.released, 1);
""")


@pytest.mark.parametrize("operation", ["cancel", "reset", "slot"])
def test_cancel_reset_and_slot_change_abort_reader_and_ignore_stale_events(operation: str) -> None:
    action = {
        "cancel": "w.ctx.stopCategoryBlitz();",
        "reset": "w.ctx.resetCategoryBlitz();",
        "slot": "w.ctx.workspaceSlot = 'eu_main'; await w.dispatch('workspace-slot-change');",
    }[operation]
    run_node(r"""
const w = await world(); await w.live(); await w.start(); const stream = w.streams[0];
emit(stream, [initLive, { type: 'progress', cost_receipt: receipt(0.025), provider_statuses: [{ provider: 'exa', status: 'complete' }] }, { type: 'batch', batch_items: [item()] }]);
await flush();
""" + action + r"""
await flush(); const status = w.get('blitz-status').textContent;
emit(stream, [{ type: 'batch', batch_items: [item('stale')] }, complete(2)]); await flush(); w.paint();
assert.equal(w.get('blitz-status').textContent, status); assert.equal(w.posts()[0].options.signal.aborted, true);
assert.ok(stream.cancelled >= 1); assert.equal(stream.released, 1); assert.equal(w.posts().length, 1);
""" + (r"""
assert.match(status, /已取消.*仍可能计费/); assert.match(w.get('blitz-tele-cost').textContent, /\$0.0250/);
assert.match(w.get('blitz-tele-ad').textContent, /1 条/);
""" if operation == "cancel" else "assert.match(w.get('blitz-tele-ad').textContent, /0 条/);"))


def test_cancelled_pending_post_cannot_overwrite_replacement_run() -> None:
    run_node(r"""
const w = await world({ deferLive: true }); await w.live(); await w.start();
const first = w.posts()[0]; w.ctx.resetCategoryBlitz();
w.ctx.workspaceSlot = 'eu_main'; await w.dispatch('workspace-slot-change'); await w.start();
w.pendingResponses[1](); await flush(); emit(w.streams[1], [initLive, { type: 'batch', batch_items: [item('current')] }, complete()]); await flush();
const status = w.get('blitz-status').textContent;
w.pendingResponses[0](); await flush(); emit(w.streams[0], [initLive, { type: 'batch', batch_items: [item('old')] }, complete()]); await flush();
assert.equal(first.options.signal.aborted, true); assert.equal(w.streams[0].cancelled, 1);
assert.equal(w.get('blitz-status').textContent, status); assert.equal(w.nodes().filter(node => node.dataset.adId === 'old').length, 0);
assert.equal(w.posts()[1].options.headers['X-ADG-Workspace'], 'eu_main'); assert.equal(w.posts().length, 2);
""")


@pytest.mark.parametrize("override", [
    "{ registry: { data_source_mode: 'live_provider' } }",
    "{ registry: { supported_modes: ['turbo_corpus'] } }",
    "{ registry: { supported_modes: 'turbo_corpus,live_tri_key' } }",
    "{ role: 'guest' }",
    "{ role: '' }",
])
def test_registry_and_role_fail_closed_before_paid_post(override: str) -> None:
    run_node("const w = await world(" + override + r"""); await w.live(); await w.start();
assert.equal(w.posts().length, 0); assert.equal(w.get('blitz-status').className, 'pill err');
""")


@pytest.mark.parametrize("field,value", [
    ("blitz-budget", "0"), ("blitz-budget", "-1"), ("blitz-budget", "5.01"),
    ("blitz-budget", "NaN"), ("blitz-brand-count", "0"), ("blitz-brand-count", "1.5"),
    ("blitz-brand-count", "33"),
])
def test_invalid_live_inputs_never_send(field: str, value: str) -> None:
    run_node(f"const w = await world(); await w.live(); w.get('{field}').value = '{value}';" + r"""
await w.start(); assert.equal(w.posts().length, 0); assert.match(w.get('blitz-status').textContent, /实时预算须大于 0/);
""")


@pytest.mark.parametrize("frames", [
    "[{ type: 'init', data_source_mode: 'synthetic_corpus' }]",
    "[{ type: 'batch', batch_items: [item()] }]",
    "[initLive, { type: 'batch', batch_items: [item(), item()] }]",
    "[initLive, { type: 'batch', batch_items: [item('bad', 'synthetic_corpus')] }]",
    "[initLive, { type: 'batch', batch_items: [item('')] }]",
    "[initLive, complete(1)]",
    "[initLive, complete(0, { status: 'cancelled' })]",
])
def test_source_ids_and_terminal_counts_are_validated(frames: str) -> None:
    run_node("const w = await world(); await w.live(); await w.start(); emit(w.streams[0], " + frames + r""");
await flush(); assert.equal(w.get('blitz-status').className, 'pill err'); assert.equal(w.posts().length, 1);
assert.match(w.get('blitz-tele-ad').textContent, /0 条/);
""")


def test_http_failure_and_bad_json_never_retry_paid_request() -> None:
    run_node(r"""
const w = await world({ liveResponse: { ok: false, status: 403, json: async () => ({ detail: 'Live collection requires operator/admin' }) } });
await w.live(); await w.start(); assert.match(w.get('blitz-status').textContent, /operator\/admin/); assert.equal(w.posts().length, 1);
const bad = await world(); await bad.live(); await bad.start();
bad.streams[0].push({ done: false, value: new TextEncoder().encode('data: {bad}\n\n') }); await flush();
assert.match(bad.get('blitz-status').textContent, /数据解析失败/); assert.equal(bad.posts().length, 1); assert.equal(bad.streams[0].released, 1);
""")


@pytest.mark.parametrize("change", [
    "delete invalid.has_estimates;", "invalid.has_estimates = false;",
    "invalid.unconfirmed_cost_usd = null;", "invalid.breakdown[0].cost_basis = 'free';",
])
def test_invalid_estimate_metadata_never_becomes_confirmed_bill(change: str) -> None:
    run_node(r"""
const w = await world(); await w.live(); await w.start();
emit(w.streams[0], [initLive, { type: 'progress', cost_receipt: receipt(0.012) }]); await flush();
const invalid = receipt(0.04);
""" + change + r"""
emit(w.streams[0], [{ type: 'error', error: 'upstream failed', cost_receipt: invalid }]); await flush();
assert.equal(w.get('blitz-status').className, 'pill err'); assert.match(w.get('blitz-status').textContent, /费用估算回执格式异常/);
assert.match(w.get('blitz-tele-cost').textContent, /含估算 \$0.0120/); assert.doesNotMatch(w.get('blitz-tele-cost').textContent, /0.0400/);
assert.equal(w.posts().length, 1);
""")


def test_duplicate_start_does_not_double_charge_and_selection_cancels() -> None:
    run_node(r"""
const w = await world(); await w.live(); await w.start(); await w.start();
assert.equal(w.posts().length, 1);
w.get('blitz-mode').value = 'turbo_corpus'; await w.get('blitz-mode').fire('change'); await flush();
assert.equal(w.posts()[0].options.signal.aborted, true); assert.equal(w.streams[0].released, 1);
assert.equal(w.sources.length, 0); assert.match(w.get('blitz-disclosure').textContent, /合成语料演练/);
""")


def test_module_stays_within_existing_delivery_size_budget() -> None:
    assert len(UI.read_text().splitlines()) <= 350
