# AD-Growth v2.1: Maternal Ad Intelligence & ROAS Action Engine

> Built for Momcozy growth and creative teams. Benchmark matrix: Momcozy vs Eufy, Elvie, Medela, and Spectra.

AD-Growth turns maternal ad intelligence into action: longevity-weighted signal processing, a strict 16-dimension maternal taxonomy, FFmpeg multimodal enrichment, landing-page leak auditing, white-space discovery, Feishu/DingTalk alert cards, a local FastAPI war-room, and FastMCP tools.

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
tests/                     regression tests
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
