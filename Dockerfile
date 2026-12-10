FROM python:3.12.16-slim-trixie@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b AS build

COPY --from=ghcr.io/astral-sh/uv:0.11.28@sha256:0f36cb9361a3346885ca3677e3767016687b5a170c1a6b88465ec14aefec90aa /uv /uvx /bin/

ENV UV_NO_EDITABLE=1 \
  UV_COMPILE_BYTECODE=1 \
  UV_LINK_MODE=copy
WORKDIR /build

COPY pyproject.toml uv.lock .python-version README.md LICENSE ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12.16-slim-trixie@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b AS runtime

ARG VERSION=0.1.0
ARG VCS_REF=unknown
ARG BUILD_DATE=unknown
LABEL org.opencontainers.image.title="OpenSource Security Observatory" \
  org.opencontainers.image.version="${VERSION}" \
  org.opencontainers.image.revision="${VCS_REF}" \
  org.opencontainers.image.created="${BUILD_DATE}" \
  org.opencontainers.image.licenses="Apache-2.0"

ENV PYTHONDONTWRITEBYTECODE=1 \
  PYTHONUNBUFFERED=1 \
  PATH="/opt/venv/bin:${PATH}"

RUN apt-get update \
  && apt-get install -y --no-install-recommends \
  libc-bin \
  libc6 \
  libssl3t64 \
  openssl \
  openssl-provider-legacy \
  libzstd1 \
  && rm -rf /var/lib/apt/lists/* \
  && groupadd --system observatory \
  && useradd --system --gid observatory --home-dir /app \
  --shell /usr/sbin/nologin observatory

WORKDIR /app

COPY --from=build /build/.venv /opt/venv
COPY configs ./configs
COPY docs ./docs
COPY LICENSE ./
RUN mkdir -p /app/data && chown observatory:observatory /app/data

USER observatory
EXPOSE 8000
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["/opt/venv/bin/python", "-c", "import httpx; httpx.get('http://127.0.0.1:8000/api/v1/health', timeout=3).raise_for_status()"]

ENTRYPOINT ["/opt/venv/bin/python", "-m", "observatory.cli"]
CMD ["web", "--config", "configs/django-vertical-slice.yaml", "--host", "0.0.0.0", "--port", "8000"]
