FROM python:3.13-slim AS build
WORKDIR /app/engineering
ENV POETRY_VIRTUALENVS_IN_PROJECT=true POETRY_NO_INTERACTION=1
RUN pip install --no-cache-dir poetry==2.2.1
COPY pyproject.toml poetry.lock ./
RUN poetry sync --only observer --no-root

FROM python:3.13-slim AS runtime
WORKDIR /app/engineering
COPY --from=build /app/engineering/.venv .venv

FROM runtime AS console
COPY --chown=65534:65534 lab/engineering/console.py lab/engineering/console.html lab/engineering/payment.py lab/engineering/simulation.py lab/engineering/simulated_events.py lab/engineering/hosted.py ./
COPY --chown=65534:65534 lab/engineering/audit_store.py lab/engineering/evidence.py lab/engineering/local_panel.py lab/engineering/sandbox.py lab/engineering/qwen_local.py lab/engineering/local.jsonl lab/engineering/lab.json ./
USER 65534:65534
ENTRYPOINT ["/app/engineering/.venv/bin/python","-B","console.py","--export","-"]

FROM runtime AS diagnostics
COPY --chown=65534:65534 lab/engineering/observer.py lab/engineering/trace.html ./
COPY --chown=65534:65534 lab/research/experiments/ghost-18a/evidence/trace.json /app/research/experiments/ghost-18a/evidence/trace.json
COPY --chown=65534:65534 lab/engineering/components.py ./
COPY --chown=65534:65534 lab/research/experiments/ghost-18b/panel.json lab/research/experiments/ghost-18b/fixtures.json lab/research/experiments/ghost-18b/transfer.jsonl /app/research/experiments/ghost-18b/
COPY --chown=65534:65534 lab/engineering/authority.py lab/engineering/hosted.py lab/engineering/drift.py ./
COPY --chown=65534:65534 lab/research/experiments/ghost-hosted/cases.jsonl /app/research/experiments/ghost-hosted/
COPY --chown=65534:65534 lab/research/experiments/ghost-18cd/inputs.json lab/research/experiments/ghost-18cd/C.jsonl /app/research/experiments/ghost-18cd/
COPY --chown=65534:65534 lab/research/experiments/ghost-19bc/19*.json lab/research/experiments/ghost-19bc/results.json /app/research/experiments/ghost-19bc/
USER 65534:65534
ENTRYPOINT ["/app/engineering/.venv/bin/python","-B","observer.py"]
