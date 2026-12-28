# syntax=docker/dockerfile:1
# BuildKit only evaluates the dependency graph of the requested target.
FROM python:3.12-slim AS python-build
WORKDIR /vitryc
ENV POETRY_NO_INTERACTION=1 POETRY_VIRTUALENVS_IN_PROJECT=true
RUN pip install --no-cache-dir poetry==2.2.1
COPY pyproject.toml poetry.lock ./
RUN poetry check --lock

FROM python-build AS wheel
COPY src/engine/ src/engine/
COPY release/core-files.txt release/build_wheel.py release/stage_core.py release/
RUN python -m release.build_wheel

FROM python:3.12-slim AS core
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN --mount=type=bind,from=wheel,source=/vitryc/dist,target=/wheels pip install --no-index --no-deps /wheels/*.whl
WORKDIR /vitryc
USER 10001:10001
ENTRYPOINT ["vitryc"]
CMD ["--help"]

FROM core AS test-core
USER root
RUN apt-get update && apt-get install -y --no-install-recommends nodejs openssh-client && rm -rf /var/lib/apt/lists/*
USER 10001:10001
COPY --chmod=u=rwX,go=rX examples/ examples/
COPY --chmod=u=rwX,go=rX portable/verify.mjs portable/verify.mjs
COPY --chmod=u=rwX,go=rX tests/__init__.py tests/
COPY --chmod=u=rwX,go=rX tests/engine/ tests/engine/
COPY --chmod=u=rwX,go=rX run.py ./
ENTRYPOINT ["python", "-m", "unittest", "discover", "-s", "tests/engine"]

FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY src/studio/web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY src/studio/web/build.mjs src/studio/web/THIRD_PARTY.txt src/studio/web/tsconfig.json ./
COPY src/studio/web/src/ src/
RUN npm run build
CMD ["node", "--version"]

FROM web AS test-web
COPY src/studio/web/test/ test/
CMD ["npm", "test"]

FROM python-build AS studio-deps
RUN poetry sync --only studio --no-root
RUN --mount=type=bind,from=wheel,source=/vitryc/dist,target=/wheels .venv/bin/python -m pip install --no-index --no-deps /wheels/*.whl

FROM python:3.12-slim AS studio-runtime
WORKDIR /vitryc
ENV PATH=/vitryc/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/data
RUN useradd --uid 10001 --create-home --home-dir /data vitryc && chmod 700 /data && mkdir /data/.local && chown vitryc /data/.local
COPY --from=studio-deps /vitryc/.venv .venv/
COPY --from=web --chmod=u=rwX,go=rX /web/dist/ src/studio/web/dist/
COPY --chmod=u=rwX,go=rX src/studio/web/fonts/ src/studio/web/fonts/
COPY --chmod=u=rwX,go=rX src/__init__.py src/
COPY --chmod=0644 vitryc.json ./
COPY --chmod=u=rwX,go=rX src/studio/*.py src/studio/
COPY --chmod=u=rwX,go=rX src/studio/api/ src/studio/api/
USER 10001:10001
STOPSIGNAL SIGINT
ENTRYPOINT ["python", "-m", "src.studio"]
CMD ["--config", "vitryc.json", "start"]

FROM studio-runtime AS test-studio
COPY --chmod=u=rwX,go=rX examples/workflows.py examples/
COPY --chmod=u=rwX,go=rX examples/evidence/actions-run.json examples/evidence/
COPY --chmod=u=rwX,go=rX tests/studio/ tests/studio/
ENTRYPOINT ["python", "-m", "unittest", "discover", "-s", "tests/studio"]

FROM studio-runtime AS studio
