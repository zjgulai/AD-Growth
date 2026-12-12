---
title: ADR-007 Production Security, Single-Worker DuckDB Locking and Docker Delivery
doc_type: architecture
module: ad-growth
topic: prod-security-and-docker
status: stable
created: 2026-12-12
updated: 2026-12-12
owner: self
source: human+ai
---

# ADR-007/008/009: Production Security & Tencent Cloud Docker Delivery

## ADR-007 Private-by-Default Auth with Three-Role RBAC (No Public Demo Mode)

- Status: Accepted
- Context: v4.0-prod is deployed on the public internet for the internal team plus invited guests only. There is no anonymous demo site.
- Decision: Fail-closed HMAC-SHA256 signed HttpOnly session cookie auth implemented with the Python standard library only (`hmac`, `hashlib`, `base64`, `json`). Accounts live in `AUTH_USERS_JSON` with three roles: `admin` (full read/write), `operator` (uploads, diagnostics, streaming, exports; no global redline mutation, no real webhook pushes), and `guest` (read-only full workspace access; hard-blocked from writes, CSV overrides, paid scraping/LLM burn and group pushes). Guests support `expires` (`YYYY-MM-DD`) auto-revocation. Whitelisted without login: `/healthz`, `/login`, `/api/auth/login`, `/api/auth/logout`, `/static/warroom.css`, favicon. `AUTH_ENABLED` defaults to `false` so local CLI development and all historical tests keep passing unchanged; production compose forces `AUTH_ENABLED=true` and fails closed at boot when `SESSION_SECRET` is missing or weak.
- Consequences: Zero new heavy dependencies (no Redis, SQLAlchemy, PyJWT, passlib). Session invalidation is by expiry (7 days) and secret rotation.

## ADR-008 DuckDB Single-Worker Async with In-Process Write Lock

- Status: Accepted
- Context: DuckDB is an embedded in-process database; multiple uvicorn workers writing the same `.duckdb` file cause lock crashes.
- Decision: The Dockerfile hard-codes `uvicorn --workers 1`. A shared `threading.RLock` (`ad_growth/db_lock.py::DB_WRITE_LOCK`) serializes every write transaction in `storage.py` and `runtime_config.py`. A single async FastAPI process comfortably serves a hundred-person team for this read-heavy analytics workload.
- Consequences: Horizontal scaling requires moving to a client-server database later; out of scope by design.

## ADR-009 Zero-Trust Network & Disk Isolation (LFI + SSRF + Cloud Metadata)

- Status: Accepted
- Context: Public deployment must not read server-local files or fetch attacker-controlled internal URLs. Tencent Cloud metadata endpoints (`169.254.0.23`, `metadata.tencentyun.com`) are high-value SSRF targets.
- Decision: Production forces `ALLOW_LOCAL_MEDIA_PATH=false`; non-http(s) media inputs raise `ValueError` before any cache lookup or offline fallback. All outbound fetches (landing pages, media download) go through `safe_fetch_bytes()`: full A/AAAA DNS resolution with private/loopback/link-local/reserved rejection, no blind redirect following (per-hop re-validation, max 3), strict byte caps. A deterministic pre-flight gate (`enforce_media_input_policy`) blocks metadata IP literals even when no fetch would occur.
- Consequences: Legitimate intranet media sources are unreachable in production; use public URLs or upload CSVs instead.

## Deployment Topology Decision (Server-Specific Amendment)

- The spec's Caddy 80/443 edge mode is retained in `docker-compose.yml` as the `caddy-edge` profile for generic self-contained deployments.
- On the production Tencent host (`81.68.192.59`), a host-level nginx already owns 80/443 and serves every existing product. AD-Growth therefore deploys in **host-nginx mode**: the container publishes `127.0.0.1:8100` only, the host nginx terminates TLS for `aigc.sagegogo.com` with a certbot-issued Let's Encrypt certificate, and Docker exposes nothing publicly. This preserves every pre-existing container and matches the server's established per-subdomain conf.d pattern.

## Build Reliability Hardening (Post-Review Amendment)

Three operational hardenings were added after local build verification exposed real failure modes, none of which change the runtime security posture:

1. **HTTPS apt mirror + bounded retry loop**: plain-HTTP mirror fetches were intermittently reset by middleboxes (random 502/EOF on small packages). The Dockerfile now rewrites `deb.debian.org` to `https://<APT_MIRROR>` and retries the install up to 6 times in the same layer; because the docker base image only purges `/var/cache/apt/archives` after *successful* invocations, failed passes keep their downloaded `.deb` files, so each retry only fetches the few missing packages. `APT_MIRROR` remains a build argument (default `mirrors.ustc.edu.cn`) so non-China builders can empty it to use the stock Debian sources.
2. **Seed CSV self-healing entrypoint** (`deploy/docker-entrypoint.sh`): the `./runtime_data:/app/data` bind mount shadows the seed/sample CSVs baked into the image. The entrypoint restores any missing CSV from `/app/seed_data_baseline` before exec, which also makes volume wipes self-healing.
3. **Fail-fast writability check**: a fresh host-side `runtime_data` directory is owned by root, which the non-root container user cannot write. The entrypoint now exits with an explicit remediation message instead of crash-looping opaquely; the documented SOP is `mkdir -p runtime_data && chown -R 10001:10001 runtime_data` before first boot.
