# --- Stage 1: build ---
FROM python:3.14-slim AS builder

WORKDIR /app

COPY pyproject.toml README.md uv.lock* ./
COPY src/ src/

RUN pip install --no-cache-dir uv \
    && uv pip install --system --no-cache ".[redis]"

# --- Stage 2: runtime ---
FROM python:3.14-slim

LABEL org.opencontainers.image.source="https://github.com/Gaulim/fulcrum-acp"
LABEL org.opencontainers.image.description="Fulcrum ACP — Agent Control Plane"

RUN groupadd --gid 1000 fulcrum \
    && useradd --uid 1000 --gid fulcrum --create-home fulcrum

WORKDIR /app

COPY --from=builder /usr/local/lib/python3.14/site-packages /usr/local/lib/python3.14/site-packages
COPY --from=builder /usr/local/bin/flc /usr/local/bin/flc
COPY src/ src/
COPY fulcrum.docker.yaml fulcrum.yaml

ENV FULCRUM_HOME=/app/data
RUN mkdir -p /app/data /app/logs && chown -R fulcrum:fulcrum /app

USER fulcrum

EXPOSE 8443

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8443/api/health')"]

ENTRYPOINT ["python", "-m", "fulcrum"]
