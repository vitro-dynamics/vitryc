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
COPY lab/neural/web/ /lab/neural/web/
COPY lab/neural/payments.json /lab/neural/payments.json
RUN npm run build

FROM web AS test-web
COPY src/studio/web/test/ test/
CMD ["npm", "test"]

# Offline distribution: static browser lab plus a standard-library loopback runner.
FROM python:3.12-slim AS neural-package
WORKDIR /kit
COPY lab/__init__.py lab/__init__.py
COPY lab/neural/ lab/neural/
COPY src/engine/adapters.py src/engine/adapters.py
COPY src/engine/observation/binding.py src/engine/observation/binding.py
COPY --from=web /web/dist/Neural.html src/studio/web/dist/Neural.html
RUN python -B -m lab.neural.package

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
COPY pyproject.toml ./
COPY src/ src/
RUN pip install --no-cache-dir -e ".[studio,dev]"

# Interactive local Python container (used by `make py`, `make shell`, `make test`, `make demo`)
FROM python-base AS dev
COPY --from=web /web/dist/ /vitryc/src/studio/web/dist/
COPY vitryc.json run.py ./
COPY examples/ examples/
COPY tests/ tests/
COPY lab/neural/ lab/neural/
COPY lab/verification/ lab/verification/
COPY lab/__init__.py lab/__init__.py
ENTRYPOINT ["python", "-B"]
CMD ["-m", "vitryc.commands.cli"]

# Standalone Studio server container (works with Postgres+Electric or local SQLite)
FROM python-base AS studio
ENV HOME=/data \
    VITRYC_STUDIO_BIND=0.0.0.0
RUN useradd --uid 10001 --create-home --home-dir /data vitryc \
    && chmod 700 /data \
    && mkdir -p /data/.local/share/vitryc-studio /data/.vitryc /data/reviews \
    && chown -R vitryc:vitryc /data
COPY --from=web /web/dist/ /vitryc/src/studio/web/dist/
COPY vitryc.json ./
COPY examples/registry_agent.py examples/registry_agent.py
COPY examples/integrations/outcome_review.py examples/integrations/self_host_ai.py examples/integrations/
# Private checkouts may have 0700/0600 modes. Normalize only packaged code and assets.
RUN chmod -R u=rwX,go=rX src examples vitryc.json
USER 10001:10001
STOPSIGNAL SIGINT
EXPOSE 8129
ENTRYPOINT ["python", "-B", "-m", "src.studio"]
CMD ["--config", "vitryc.json", "--home", "/data/.local/share/vitryc-studio", "start", "--port", "8129", "--db", "/data/.vitryc/traces.sqlite3"]

FROM dev AS test-core
ENTRYPOINT ["python", "-B", "-m", "unittest", "discover", "-s", "tests/engine"]

FROM dev AS test-studio
ENTRYPOINT ["python", "-B", "-m", "unittest", "tests/studio/test_electric_proxy.py", "tests/studio/test_local_studio_e2e.py"]
