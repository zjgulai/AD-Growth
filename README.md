# AD-Growth v3.6: Real L0 Order Reconciliation & Cross-Repo Governance Center

> Built for Momcozy growth and creative teams. Benchmark matrix: Momcozy vs Eufy, Elvie, Medela, and Spectra.

AD-Growth combines market-facing maternal ad intelligence with AD-Agent-style operating discipline: a four-workspace deep-space glass executive war-room, slide-over inspector, drag-and-drop bilingual Meta Ads Manager CSV ingestion, currency and summary-row reconciliation, By-Day aggregation with peak CTR recovery, longevity-weighted 16-dimension creative analysis, FFmpeg multimodal enrichment, landing-page leak auditing, SKU margin and inventory gates, C1-C23 dual-caliber economics, G0-G8 diagnostics, TCPL 80/20 testing slots, eight-gate five-part action tickets, knowledge staging, real-time SSE category streaming, Feishu/DingTalk alerts, a local FastAPI war-room, and 20 FastMCP tools.

v3.2 centralizes runtime thresholds, channel redlines, TCPL rules, G0-G8 gates, right-brain intelligence parameters, and the six-SKU maternal economics matrix in `ad_growth/runtime_config.py` with DuckDB persistence and cross-process hot reload. v3.3 adds three built-in maternal operating presets (`daily_steady`, `peak_promo_scale`, `tiktok_profit_defense`), custom preset CRUD, and a preset card wall in the configuration center. Built-in presets switch scalar operating thresholds without overwriting live SKU inventory/AOV data; custom presets can optionally freeze a six-SKU snapshot. v3.4 adds a zero-CDN executive weekly snapshot exporter. v3.6 adds real Shopify/Amazon third-party order reconciliation into the L0 G2 gate: multi-line orders are deduplicated, cancelled/refunded rows stripped, EN/ZH CSVs decoded, currency normalized with live FX, Meta-UTM scope auto-detected, and discrepancy beyond the runtime threshold triggers P0-HALT across web, report, and MCP. v3.5 adds the cross-repo AD-Agent staging bridge: `.env` or explicit MCP parameters resolve a local AD-Agent repository, cards are written only inside `staging/`, local 9-field/3-section/50MB prechecks fail closed, `.md` + `.graph.json` + `.manifest.json` artifacts are emitted idempotently, and `AD-Agent/src/kb_audit.py` can be executed with the AD-Agent virtualenv for external audit evidence. Direct writes to `cards/` and traversal are blocked. The web configuration center and the 20-tool MCP server read active values directly; valid edits in either process apply without restart while preserving the v3.1 safety contract for unmeasured funnel metrics, CSV size limits, mixed-currency rejection, and learning-lock/L4 priority ordering.

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
pytest
python app.py
```

Open <http://127.0.0.1:8000>. The project works without an LLM key through a deterministic maternal-domain engine. Add `PROXY_BASE_URL` and `PROXY_API_KEY` to `.env` for live multimodal and classifier inference.

## Repository map

```text
ad_growth/                 core engine package
app.py                     FastAPI war-room server
mcp_server.py              FastMCP server
static/index.html          local web war-room
data/maternal_5brands_seed.csv
docs/                      spec, tickets, ADRs, executive deck
tests/                     regression, v3 dual-brain, Meta CSV, runtime-config, scenario-preset, report-exporter and cross-repo bridge and L0 order-reconciliation contract tests
```

## MCP configuration

```json
{
  "mcpServers": {
    "momcozy-ad-growth": {
      "command": "python",
      "args": ["/absolute/path/to/AD-Growth/mcp_server.py"]
    }
  }
}
```

## Security

Never commit API keys or webhook secrets. `.env` is ignored by Git.
