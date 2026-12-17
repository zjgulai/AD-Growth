FROM python:3.11-slim

ARG APT_MIRROR=mirrors.ustc.edu.cn
ARG PIP_INDEX_URL=https://mirrors.cloud.tencent.com/pypi/simple

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PIP_NO_CACHE_DIR=1

# Replace Debian mirror for fast Tencent Cloud builds & install ffmpeg + curl (for healthcheck)
RUN if [ -n "${APT_MIRROR}" ] && [ -f /etc/apt/sources.list.d/debian.sources ]; then \
      sed -i "s|http://deb.debian.org|https://${APT_MIRROR}|g; s|http://security.debian.org|https://${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources; \
    fi && \
    apt-get -o Acquire::Retries=5 update && \
    ok=0; \
    for attempt in 1 2 3 4 5 6; do \
      if apt-get -o Acquire::Retries=5 install -y --no-install-recommends ffmpeg curl ca-certificates; then ok=1; break; fi; \
      echo "apt install attempt ${attempt} incomplete; reusing cached debs and retrying"; sleep 4; \
    done; \
    [ "${ok}" = "1" ] && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip -i "${PIP_INDEX_URL}" && \
    pip install -r /app/requirements.txt -i "${PIP_INDEX_URL}"

COPY . /app

# Create non-root runtime user & writable data dir.
# Seed/sample CSVs are snapshotted outside the runtime volume shadow path;
# the entrypoint restores them into /app/data when missing (first boot / volume reset).
RUN useradd -m -u 10001 adgrowth && \
    mkdir -p /app/data/reports /app/data/mm_cache /app/data/ad_agent_staging && \
    mkdir -p /app/seed_data_baseline && \
    cp /app/data/*.csv /app/seed_data_baseline/ 2>/dev/null || true; \
    cp /app/deploy/docker-entrypoint.sh /app/docker-entrypoint.sh && \
    chmod +x /app/docker-entrypoint.sh && \
    chown -R adgrowth:adgrowth /app

USER adgrowth
ARG ADG_RELEASE_SHA=unknown
LABEL org.opencontainers.image.revision=$ADG_RELEASE_SHA
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/healthz || exit 1

# CRITICAL (ADR-008): Keep --workers 1 for embedded DuckDB write safety!
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips=*"]
