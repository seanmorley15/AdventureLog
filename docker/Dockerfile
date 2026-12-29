# syntax=docker/dockerfile:1
#
# Unified AdventureLog image definitions — build from repository root:
#   docker build -f docker/Dockerfile --target frontend -t adventurelog-frontend .
#   docker build -f docker/Dockerfile --target backend  -t adventurelog-backend .
#   docker build -f docker/Dockerfile --target aio     -t adventurelog .
#
# Or: docker buildx bake -f docker/docker-bake.hcl

ARG PNPM_VERSION=10.32.1

# ---------------------------------------------------------------------------
# Shared build stages
# ---------------------------------------------------------------------------

FROM node:22-bookworm-slim AS node-runtime

# Built on the machine's own platform for every target: the output is plain JavaScript, and Node.js crashes
# under QEMU's arm64 emulation, which leaves pnpm waiting until the CI job is stopped.
FROM --platform=$BUILDPLATFORM cgr.dev/chainguard/node:latest-dev@sha256:dca4f15bfa9c04fd3051d969672408a1eacd9108de2f552f10cbb8e1ec7b9696 AS frontend-build
ARG PNPM_VERSION
USER root
WORKDIR /app
ENV PNPM_HOME="/pnpm"
ENV PATH="$PNPM_HOME:$PATH"
RUN corepack enable && corepack prepare pnpm@${PNPM_VERSION} --activate
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml frontend/.npmrc* ./
RUN pnpm install --frozen-lockfile
COPY frontend/ .
RUN rm -f .env && pnpm run build
ENV CI=true
RUN pnpm prune --prod

FROM python:3.13-slim AS backend-builder
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /code
RUN apt-get update && apt-get install -y --no-install-recommends \
      git \
      gdal-bin \
      libgdal-dev \
    && apt-get clean && rm -rf /var/lib/apt/lists/*
COPY backend/server/requirements.txt /code/
RUN pip install --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && rm -f /usr/local/lib/python3.13/site-packages/pip/_vendor/bom.cdx.json

# Shared Django runtime used by backend and Standard Deployment images.
FROM python:3.13-slim AS backend-runtime
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV DEBIAN_FRONTEND=noninteractive
# glibc opens up to 8 malloc arenas per core for threaded programs and rarely gives the memory
# back, so RSS only grows after heavy requests. Two arenas keeps threads fast and memory flat.
ENV MALLOC_ARENA_MAX=2
WORKDIR /code
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates \
      postgresql-client \
      gdal-bin \
      nginx \
      memcached \
      supervisor \
      fonts-noto-core \
    && apt-get clean && rm -rf /var/lib/apt/lists/*
COPY --from=backend-builder /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
COPY --from=backend-builder /usr/local/bin /usr/local/bin
COPY backend/server /code/
COPY docker/shared/entrypoint-common.sh /code/scripts/entrypoint-common.sh
RUN chmod +x /code/scripts/entrypoint-common.sh \
    && mkdir -p /code/static /code/media
RUN python3 manage.py collectstatic --noinput --verbosity 2

# ---------------------------------------------------------------------------
# Production targets
# ---------------------------------------------------------------------------

FROM cgr.dev/chainguard/node:latest@sha256:97f41c37a536f36b4c0690d315338f62ec3eb2c79e119567389150faaeea7b5b AS frontend
LABEL org.opencontainers.image.title="AdventureLog Frontend" \
      org.opencontainers.image.description="AdventureLog SvelteKit frontend (SSR)." \
      org.opencontainers.image.source="https://github.com/seanmorley15/AdventureLog" \
      org.opencontainers.image.licenses="GPL-3.0"
WORKDIR /app
ENV NODE_ENV=production
# V8 sizes its heap from the host's memory and collects lazily, so an idle SSR server keeps
# far more than it needs. Override NODE_OPTIONS to raise the cap for very large collections.
ENV NODE_OPTIONS=--max-old-space-size=256
ENV MALLOC_ARENA_MAX=2
COPY --from=frontend-build /app/build ./build
COPY --from=frontend-build /app/node_modules ./node_modules
COPY --from=frontend-build /app/package.json ./package.json
COPY frontend/start.js ./start.js
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD ["node", "-e", "fetch('http://127.0.0.1:3000/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"]
CMD ["start.js"]

FROM backend-runtime AS backend
LABEL org.opencontainers.image.title="AdventureLog Backend" \
      org.opencontainers.image.description="AdventureLog Django backend with nginx gateway." \
      org.opencontainers.image.source="https://github.com/seanmorley15/AdventureLog" \
      org.opencontainers.image.licenses="GPL-3.0"
COPY docker/shared/nginx-backend.conf /etc/nginx/nginx.conf
COPY docker/shared/supervisord-backend.conf /etc/supervisor/conf.d/supervisord.conf
COPY backend/entrypoint.sh /code/entrypoint.sh
RUN chmod +x /code/entrypoint.sh
EXPOSE 80 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=5 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:80/health/')"
ENTRYPOINT ["/code/entrypoint.sh"]
CMD ["supervisord", "-c", "/etc/supervisor/conf.d/supervisord.conf"]

FROM backend-runtime AS aio
LABEL org.opencontainers.image.title="AdventureLog Standard Deployment" \
      org.opencontainers.image.description="All-in-one AdventureLog container with frontend and backend on a single port." \
      org.opencontainers.image.source="https://github.com/seanmorley15/AdventureLog" \
      org.opencontainers.image.licenses="GPL-3.0"
ENV NODE_ENV=production
COPY --from=node-runtime /usr/local/bin/node /usr/local/bin/node
RUN ln -sf /usr/local/bin/node /usr/bin/node
COPY --from=frontend-build /app/build /app/build
COPY --from=frontend-build /app/node_modules /app/node_modules
COPY --from=frontend-build /app/package.json /app/package.json
COPY frontend/start.js /app/start.js
COPY docker/shared/nginx-aio.conf /etc/nginx/nginx.conf
COPY docker/shared/supervisord-aio.conf /aio/supervisord.conf
COPY docker/aio/env-setup.sh /aio/env-setup.sh
COPY docker/aio/entrypoint.sh /aio/entrypoint.sh
RUN chmod +x /aio/env-setup.sh /aio/entrypoint.sh
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=5 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:80/health')"
ENTRYPOINT ["/aio/entrypoint.sh"]
CMD ["supervisord", "-c", "/aio/supervisord.conf"]
