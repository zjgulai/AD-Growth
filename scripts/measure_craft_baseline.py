#!/usr/bin/env python3
"""Measure AD-Growth craft metrics as reproducible JSON. Read-only; uses a temp DuckDB for TestClient."""
from __future__ import annotations
import argparse, json, os, re, shutil, statistics, subprocess, sys, tempfile, time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
ENUM_RE = re.compile(r"\b(ACT_[A-Z0-9_]+|ANO_[A-Z0-9_]+|explicit demo baseline|PASS_PRELIMINARY_SCREEN|HUMAN_FINAL_REVIEW_REQUIRED|BLOCKED_VETO|REVISE_REQUIRED|BLOCKED_[A-Z0-9_]+)\b")
FONT_RE = re.compile(r"font-size\s*:\s*([0-9.]+)\s*(px|rem)", re.I)
BORDER_LEFT_RE = re.compile(r"border-left(?:-width)?\s*:\s*[2-9](?:\.\d+)?px", re.I)
def _font_under_12(text: str) -> list[str]:
    return [f"{v}{u}" for v, u in FONT_RE.findall(text) if float(v) * (16.0 if u.lower() == "rem" else 1.0) < 12.0]
def _impeccable() -> dict[str, Any]:
    binary = os.getenv("IMPECCABLE_BIN") or shutil.which("impeccable")
    fallback = Path.home() / ".agents/skills/impeccable/scripts/impeccable"
    if not binary and fallback.exists():
        binary = str(fallback)
    if not binary:
        return {"available": False, "warnings": None, "by_antipattern": {}}
    proc = subprocess.run([binary, "detect", str(STATIC), "--json"], capture_output=True, text=True, cwd=ROOT)
    try:
        findings = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        return {"available": True, "warnings": None, "error": proc.stderr[-400:]}
    by_rule: dict[str, int] = {}
    for item in findings:
        key = str(item.get("antipattern") or "unknown")
        by_rule[key] = by_rule.get(key, 0) + 1
    return {"available": True, "warnings": len(findings), "by_antipattern": dict(sorted(by_rule.items())),
            "details": [{"file": Path(str(x.get("file") or "")).name, "antipattern": x.get("antipattern"), "snippet": str(x.get("snippet") or "")[:120]} for x in findings]}
def _parse_static() -> dict[str, Any]:
    from bs4 import BeautifulSoup

    html = (STATIC / "index.html").read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "html.parser")
    header = soup.select_one("header.top-nav")
    visible_controls: list[str] = []
    nav_right_direct = 0
    if header:
        def hidden(el: Any) -> bool:
            for node in [el] + list(el.parents):
                if node.name == "header":
                    break
                attrs = getattr(node, "attrs", {})
                if attrs.get("hidden") is not None:
                    return True
                if "display:none" in str(attrs.get("style") or "").replace(" ", "").lower():
                    return True
                if "account-menu" in (attrs.get("class") or []) and node is not el:
                    return True
            return False

        for el in header.select("button, a, .seg-item"):
            if not hidden(el):
                visible_controls.append(" ".join(el.get_text(" ", strip=True).split()))
        right = header.select_one(".nav-right")
        if right:
            nav_right_direct = len([c for c in right.find_all(recursive=False) if not hidden(c)])
    sub_segments: dict[str, Any] = {}
    for sid in ("sub-01-seg", "sub-02-seg", "sub-03-seg", "sub-04-seg", "sub-05-seg"):
        node = soup.find(id=sid)
        if node:
            labels = [" ".join(b.get_text(" ", strip=True).split()) for b in node.find_all("button")]
            sub_segments[sid] = {"buttons": len(labels), "total_label_chars": sum(len(x) for x in labels), "labels": labels}
    css = (STATIC / "warroom.css").read_text(encoding="utf-8")
    js_files = sorted(STATIC.glob("*.js"))
    js_html = "\n".join(p.read_text(encoding="utf-8") for p in js_files + [STATIC / "index.html", STATIC / "tools.html", STATIC / "login.html"])
    return {
        "nav_links": len(html.split('<button class="nav-link')) - 1,
        "topbar_visible_controls": len(visible_controls), "topbar_visible_labels": visible_controls,
        "nav_right_direct_children": nav_right_direct, "sub_segments": sub_segments,
        "css_undersized_font_rules": len(_font_under_12(css)), "js_html_undersized_font_refs": len(_font_under_12(js_html)),
        "css_border_left_thick": len(BORDER_LEFT_RE.findall(css)), "js_html_border_left_thick": len(BORDER_LEFT_RE.findall(js_html)),
        "static_raw_enum_literals": sorted(set(ENUM_RE.findall(js_html))),
        "index_lines": len(html.splitlines()), "css_lines": len(css.splitlines()),
        "warroom_js_lines": len((STATIC / "warroom.js").read_text(encoding="utf-8").splitlines()), "js_module_count": len(js_files),
    }

def _api_metrics() -> dict[str, Any]:
    tmp = tempfile.TemporaryDirectory(prefix="adg-measure-")
    os.environ["DUCKDB_PATH"] = str(Path(tmp.name) / "measure.duckdb")
    os.environ.setdefault("AUTH_ENABLED", "false")
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from fastapi.testclient import TestClient
    import app as app_module

    client = TestClient(app_module.app)
    requests = [
        ("GET /healthz", lambda: client.get("/healthz")),
        ("GET /api/v4/workspace-status", lambda: client.get("/api/v4/workspace-status")),
        ("GET /api/v4/trigger-hub", lambda: client.get("/api/v4/trigger-hub")),
        ("POST /api/v3-diagnose", lambda: client.post("/api/v3-diagnose", json={"daily_budget_usd": 1500})),
        ("GET /", lambda: client.get("/")),
        ("GET /static/warroom.js", lambda: client.get("/static/warroom.js")),
    ]
    out: dict[str, Any] = {}
    for name, fn in requests:
        times, status = [], None
        for _ in range(3):
            started = time.perf_counter()
            try:
                status = fn().status_code
            except Exception as exc:
                status = f"ERROR:{type(exc).__name__}"
            times.append(round((time.perf_counter() - started) * 1000, 2))
        out[name] = {"status": status, "first_ms": times[0], "median_ms": round(statistics.median(times), 2), "runs_ms": times, "cache_control": None}
    try:
        out["GET /"]["cache_control"] = client.get("/").headers.get("cache-control")
    except Exception:
        pass
    tmp.cleanup()
    return out

BROWSER_JS = r"""
const { chromium } = require('playwright');
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_PATH || undefined });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await page.goto(process.argv[1], { waitUntil: 'networkidle', timeout: 30000 });
  await page.waitForTimeout(1200);
  const re = /\b(ACT_[A-Z0-9_]+|ANO_[A-Z0-9_]+|explicit demo baseline)\b/g;
  let matches = [];
  const collect = async () => { const text = await page.evaluate(() => document.body.innerText || ''); for (const m of text.matchAll(re)) matches.push(m[0]); };
  const views = await page.locator('.nav-link').count();
  await collect();
  for (let i = 0; i < views; i++) {
    if (i > 0) { await page.locator('.nav-link').nth(i).click(); await page.waitForTimeout(400); }
    const subButtons = await page.locator('[id^="sub-0"] .seg-item').count();
    for (let j = 0; j < subButtons; j++) {
      await page.locator('[id^="sub-0"] .seg-item').nth(j).evaluate(el => el.click());
      await page.waitForTimeout(180);
      await collect();
    }
    const more = await page.locator('[id^="sub-0"] .seg-overflow-item').count();
    for (let j = 0; j < more; j++) { await page.locator('[id^="sub-0"] .seg-overflow-item').nth(j).evaluate(el => el.click()); await page.waitForTimeout(180); await collect(); }
  }
  console.log(JSON.stringify({ matches: matches.length, samples: [...new Set(matches)].slice(0, 12), views }));
  await browser.close();
})().catch(e => { console.log(JSON.stringify({ error: String(e).slice(0, 300) })); process.exit(0); });
"""

def _browser_raw_enum(base_url: str) -> dict[str, Any]:
    node, env_path = shutil.which("node"), os.getenv("PLAYWRIGHT_NODE_PATH", "")
    if not node or not env_path:
        return {"available": False, "visible_raw_enum_matches": None}
    child_env = dict(os.environ, NODE_PATH=env_path)
    child_env.setdefault("CHROME_PATH", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    try:
        proc = subprocess.run([node, "-e", BROWSER_JS, base_url or "http://127.0.0.1:8137/"], capture_output=True, text=True, env=child_env, timeout=90)
        data = json.loads((proc.stdout or "{}").strip().splitlines()[-1])
    except Exception as exc:
        return {"available": False, "visible_raw_enum_matches": None, "error": type(exc).__name__}
    if "error" in data:
        return {"available": False, "visible_raw_enum_matches": None, "error": data["error"]}
    return {"available": True, "visible_raw_enum_matches": data.get("matches", 0), "samples": data.get("samples", []), "views_scanned": data.get("views", 0)}

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=os.getenv("MEASURE_BASE_URL", ""))
    parser.add_argument("--output", default="")
    parser.add_argument("--skip-browser", action="store_true")
    args = parser.parse_args()
    result = {
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "git_commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip(),
        "static": _parse_static(), "impeccable": _impeccable(),
        "browser": _browser_raw_enum(args.base_url) if args.base_url and not args.skip_browser else {"available": False, "visible_raw_enum_matches": None},
        "api": _api_metrics(),
    }
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    print(text)
if __name__ == "__main__":
    main()
