# AD-Growth v3.4: Executive Weekly Snapshot & Scenario Runtime Center

> Built for Momcozy growth and creative teams. Benchmark matrix: Momcozy vs Eufy, Elvie, Medela, and Spectra.

AD-Growth combines market-facing maternal ad intelligence with AD-Agent-style operating discipline: a four-workspace deep-space glass executive war-room, slide-over inspector, drag-and-drop bilingual Meta Ads Manager CSV ingestion, currency and summary-row reconciliation, By-Day aggregation with peak CTR recovery, longevity-weighted 16-dimension creative analysis, FFmpeg multimodal enrichment, landing-page leak auditing, SKU margin and inventory gates, C1-C23 dual-caliber economics, G0-G8 diagnostics, TCPL 80/20 testing slots, eight-gate five-part action tickets, knowledge staging, real-time SSE category streaming, Feishu/DingTalk alerts, a local FastAPI war-room, and 18 FastMCP tools.

v3.2 centralizes runtime thresholds, channel redlines, TCPL rules, G0-G8 gates, right-brain intelligence parameters, and the six-SKU maternal economics matrix in `ad_growth/runtime_config.py` with DuckDB persistence and cross-process hot reload. v3.3 adds three built-in maternal operating presets (`daily_steady`, `peak_promo_scale`, `tiktok_profit_defense`), custom preset CRUD, and a preset card wall in the configuration center. Built-in presets switch scalar operating thresholds without overwriting live SKU inventory/AOV data; custom presets can optionally freeze a six-SKU snapshot. v3.4 adds a zero-CDN executive weekly snapshot exporter: a standalone white-background A4-printable HTML report covering the active preset, L0 health, C1-C23 dual-caliber KPIs, six-SKU risk matrix, TCPL slots, G0-G8 tickets, category pain distribution, brand benchmarks, whitespace opportunities, landing-page leaks, and the active parameter/formula appendix. The web configuration center and the 18-tool MCP server read active values directly; valid edits in either process apply without restart while preserving the v3.1 safety contract for unmeasured funnel metrics, CSV size limits, mixed-currency rejection, and learning-lock/L4 priority ordering.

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
tests/                     regression, v3 dual-brain, Meta CSV, runtime-config, scenario-preset and report-exporter contract tests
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
