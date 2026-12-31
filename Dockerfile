# syntax=docker/dockerfile:1
# Native multi-arch (Apple Silicon arm64 + x86_64) Docker targets for Vitryc.

FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY src/studio/web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY src/studio/web/build.mjs src/studio/web/THIRD_PARTY.txt src/studio/web/tsconfig.json ./
COPY src/studio/web/src/ src/
COPY src/studio/web/neural.mjs ./
COPY src/studio/web/fonts/ fonts/
COPY src/engine/domains_manifest.json /engine/domains_manifest.json
COPY src/neural/web/ /neural/web/
COPY src/neural/payments.json src/neural/reference-95.json /neural/
COPY src/neural/records/reference/summary.json /neural/records/reference/summary.json
COPY src/neural/records/transfer/summary.json /neural/records/transfer/summary.json
RUN npm run build

FROM web AS test-web
COPY src/studio/web/test/ test/
CMD ["npm", "test"]

FROM node:24-bookworm-slim AS server-deps
WORKDIR /server
COPY src/studio/server/package*.json ./
RUN npm ci --no-audit --no-fund
COPY src/studio/server/src/ src/
COPY src/studio/server/tsconfig.json ./

# Offline distribution: static browser lab plus a standard-library loopback runner.
FROM python:3.12-slim AS neural-package
WORKDIR /kit
COPY src/__init__.py src/__init__.py
COPY src/neural/ src/neural/
COPY src/engine/adapters.py src/engine/adapters.py
COPY src/engine/observation/binding.py src/engine/observation/binding.py
COPY --from=web /web/dist/Neural.html src/studio/web/dist/Neural.html
RUN python -B -m src.neural.package

FROM scratch AS neural-kit
COPY --from=neural-package /kit/dist/neural-lab/ /

FROM python:3.12-slim AS python-base
WORKDIR /vitryc
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends git openssh-client \
    && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml LICENSE NOTICE README.md ./
COPY src/ src/
RUN pip install --no-cache-dir -e ".[studio,dev]"

# Interactive local Python container (used by `make py`, `make shell`, `make test`, `make demo`, `make verify-studio`)
FROM python-base AS dev
COPY --from=web /usr/local/bin/node /usr/local/bin/node
COPY --from=web /web/dist/ /vitryc/src/studio/web/dist/
COPY vitryc.json run.py ./
COPY examples/ examples/
COPY infra/ infra/
ENTRYPOINT ["python", "-B"]
CMD ["-m", "vitryc.commands.cli"]

FROM dev AS test-core
ENTRYPOINT ["python", "-B", "-m", "unittest", "discover", "-s", "src/engine", "-t", "."]

FROM dev AS test-studio
ENTRYPOINT ["python", "-B", "-m", "unittest", "src/studio/test_electric_proxy.py", "src/studio/test_local_studio_e2e.py"]

# Standalone Python Studio server (used by `compose.yaml` studio service)
FROM python-base AS studio
ENV HOME=/data \
    VITRYC_STUDIO_BIND=0.0.0.0
RUN useradd --uid 10001 --create-home --home-dir /data vitryc \
    && mkdir -p /data/.local/share /data/.vitryc /data/reviews \
    && chmod 700 /data /data/.local /data/.local/share /data/.vitryc /data/reviews \
    && chown -R vitryc:vitryc /data
COPY --from=web /web/dist/ /vitryc/src/studio/web/dist/
COPY vitryc.json ./
COPY examples/registry_agent.py examples/stress_chain.py examples/
COPY examples/integrations/outcome_review.py examples/integrations/self_host_ai.py examples/integrations/
# Private checkouts may have 0700/0600 modes. Normalize only packaged code and assets.
RUN chmod -R u=rwX,go=rX src examples vitryc.json
USER 10001:10001
STOPSIGNAL SIGINT
EXPOSE 8129
ENTRYPOINT ["python", "-B", "-m", "src.studio"]
CMD ["--config", "vitryc.json", "--home", "/data/.local/share/vitryc-studio", "start", "--port", "8129"]

# Default production stage: Unified Better Auth + Stripe + Pothos GraphQL + Studio Web Gateway
FROM python-base AS gateway
ENV HOME=/data \
    VITRYC_STUDIO_BIND=0.0.0.0 \
    VITRYC_STUDIO_PORT=8129 \
    VITRYC_PYTHON=python3
COPY --from=server-deps /usr/local/bin/node /usr/local/bin/node
COPY --from=server-deps /server /vitryc/src/studio/server
COPY --from=web /web/dist/ /vitryc/src/studio/web/dist/
COPY vitryc.json ./
COPY examples/registry_agent.py examples/stress_chain.py examples/
RUN useradd --uid 10001 --create-home --home-dir /data vitryc \
    && mkdir -p /data/.vitryc \
    && chmod 700 /data /data/.vitryc \
    && chown -R vitryc:vitryc /data \
    && chmod -R u=rwX,go=rX src examples vitryc.json
USER 10001:10001
STOPSIGNAL SIGINT
EXPOSE 8129
ENTRYPOINT ["node", "--experimental-strip-types", "/vitryc/src/studio/server/src/main.ts"]
