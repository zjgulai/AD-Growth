# AD-Growth v3.1: Meta CSV-Driven Dual-Brain Maternal Media Engine

> Built for Momcozy growth and creative teams. Benchmark matrix: Momcozy vs Eufy, Elvie, Medela, and Spectra.

AD-Growth combines market-facing maternal ad intelligence with AD-Agent-style operating discipline: bilingual Meta Ads Manager CSV ingestion, currency and summary-row reconciliation, By-Day aggregation with peak CTR recovery, longevity-weighted 16-dimension creative analysis, FFmpeg multimodal enrichment, landing-page leak auditing, SKU margin and inventory gates, C1-C23 dual-caliber economics, G0-G8 diagnostics, TCPL 80/20 testing slots, eight-gate five-part action tickets, knowledge staging, real-time SSE category streaming, Feishu/DingTalk alerts, a local FastAPI war-room, and 11 FastMCP tools.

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
tests/                     regression, v3 dual-brain and Meta CSV contract tests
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
