# Prism Garden MCP server (Streamable HTTP at /mcp, spectator pages at /).
#
# Status: written but NOT built or run yet (no Docker daemon on the machine that wrote it).
# See docs/guide/03_operate.md before using it.
#
# - Runs ONE process with ONE worker. Matches live in memory; never set WEB_CONCURRENCY
#   or run more than one container/machine for the same public URL.
# - The server itself runs as the non-root user "app". The entrypoint starts as root only
#   to make the records directory (often a freshly mounted, root-owned volume) writable,
#   then drops privileges with setpriv.
# - Finished matches are appended to $PRISM_RECORDS_DIR (default /data/records here).
#   Mount a volume at /data to keep them across restarts and redeploys.

FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Only what the package needs (pyproject's readme lives under src/).
COPY pyproject.toml ./
COPY src ./src

RUN pip install . \
 && useradd --create-home --uid 10001 --shell /usr/sbin/nologin app \
 && mkdir -p /data/records \
 && chown -R app:app /data

COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod 0755 /usr/local/bin/docker-entrypoint.sh

# Server settings (all can be overridden at run time: -e PRISM_... or fly.toml [env]).
# PRISM_ALLOWED_HOSTS and PRISM_PUBLIC_URL MUST be set to the public host name when deploying,
# otherwise every request through the public URL gets 421.
ENV PRISM_HOST=0.0.0.0 \
    PRISM_PORT=8080 \
    PRISM_RECORDS_DIR=/data/records \
    PRISM_LOG_LEVEL=info

EXPOSE 8080

ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["prism-garden-server"]
