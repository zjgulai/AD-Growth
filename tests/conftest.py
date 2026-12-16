"""Suite isolation, set before any ad_growth import: tests must never touch the
runtime DuckDB vault (real provider keys, local SESSION_SECRET) on a dev machine."""
import os
import tempfile

_RUNTIME_SECRETS = (
    "EXA_API_KEY",
    "TIKHUB_API_KEY",
    "MONID_API_KEY",
    "SCRAPECREATORS_API_KEY",
    "APIFY_API_TOKEN",
    "FIRECRAWL_API_KEY",
    "DATAFORSEO_API_KEY",
    "LITESCRAPE_API_KEY",
    "PROXY_API_KEY",
    "MCP_GUEST_TOKEN",
)

os.environ["DUCKDB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="adg-pytest-"), "test.duckdb")
os.environ["SESSION_SECRET"] = "pytest-isolation-secret-0123456789"
for _key in _RUNTIME_SECRETS:
    os.environ.pop(_key, None)
