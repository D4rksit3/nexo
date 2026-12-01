# Nexo Server: SSH gateway + web panel.
# Built from the repo ROOT (it uses the app's import reader):
#   docker build -f server/Dockerfile -t nexo-server .
FROM python:3.12-slim

ARG VERSION=dev
LABEL org.opencontainers.image.title="Nexo Server" \
      org.opencontainers.image.description="Self-hosted SSH gateway with 2FA, per-team permissions and session recording, for the Nexo app" \
      org.opencontainers.image.source="https://github.com/D4rksit3/nexo" \
      org.opencontainers.image.url="https://github.com/D4rksit3/nexo/tree/main/server" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.version="${VERSION}"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NEXO_DATA=/data \
    HOME=/data

# Runs as uid 10001 by default, but works with any uid (TrueNAS uses 568):
# it only needs to be able to write to /data.
RUN useradd --system --uid 10001 --home-dir /data --shell /usr/sbin/nologin nexo \
 && mkdir -p /data && chown nexo:nexo /data && chmod 700 /data

WORKDIR /app
COPY server/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server/nexo_server ./nexo_server
COPY nexo/importers.py ./nexo_server/importers.py

USER 10001:10001
VOLUME ["/data"]
EXPOSE 2222 8080

HEALTHCHECK --interval=30s --timeout=10s --start-period=30s \
  CMD ["python", "-m", "nexo_server.health"]

CMD ["python", "-m", "nexo_server"]
