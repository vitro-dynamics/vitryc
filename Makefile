# Vitryc — Docker-first Developer Tools for AI Agents
# Local Python, Studio, Postgres 17, and Electric Sync (https://electric.ax/) all run in Docker.
.DEFAULT_GOAL := help
CONFIG ?= $(if $(VITRYC_CONFIG),$(VITRYC_CONFIG),vitryc.json)
PY_RUN := docker compose run --rm --no-deps python
export SOURCE_DATE_EPOCH := 1577836800

.PHONY: help build up down logs studio studio-sqlite py shell demo verify-math verify-replay test test-core test-studio test-web config

.PHONY: neural-lab

neural-lab:
	docker build --target neural-kit --output type=local,dest=dist/neural-lab .
	@echo 'Open dist/neural-lab/Neural.html or extract Vitryc-Neural-Lab.zip for the runner.'

help:
	@echo 'make neural-lab     Export the offline experiment canvas and optional Python runner'
	@echo 'make build          Build the local Python + Studio Docker images'
	@echo 'make up             Start Postgres 17 + Electric Sync + Vitryc Studio (http://127.0.0.1:8129)'
	@echo 'make self-host      Start a private, empty, single-node SQLite Studio on loopback'
	@echo 'make self-host-stop Stop that instance and retain its data'
	@echo 'make pilot-example  Review a fictional failed CI pair in private Studio'
	@echo 'make pilot-ai       Run six local chat decisions against private Studio (CHECKPOINT=...)'
	@echo 'make review-pr      Check push and PR results for HEAD in private Studio'
	@echo 'make verify-head    Read one Vitryc CI attempt for HEAD (RUN_ID=... ATTEMPT=...)'
	@echo 'make down           Stop all containers'
	@echo 'make logs           Tail Studio, Postgres, and Electric logs (shows owner token)'
	@echo 'make studio-sqlite  Run Studio standalone in Docker using SQLite (no Postgres/Electric)'
	@echo 'make py CMD="..."   Run any Python command inside the local Python container'
	@echo 'make shell          Open an interactive bash shell inside the Python container'
	@echo 'make demo           Run the Fork & Replay + offline workflows demos in Docker'
	@echo 'make verify-math    Run lab formal policy math checks in Docker'
	@echo 'make verify-replay  Check Fork & Replay against its model and a live Studio in Docker'
	@echo 'make test           Run all engine, Studio API, and web tests in Docker'
	@echo 'make try            Investigate an editable agent in Docker with Postgres + Electric'
	@echo 'make try-native     Optional host Python + SQLite version'
	@echo 'make setup          Optional native Studio with SQLite (Python 3.12, Node 24 + npm)'
	@echo 'make setup-core     Native SDK and CLI only'
	@echo 'make setup-integrations  Add optional MCP and LangChain connectors'
	@echo 'make web            Install and build the Studio web client only'
	@echo 'make verify-studio  Exercise the built client, local API and recovery after make setup'


# Docker owns Python, npm, the review profile and trace storage. Only the
# editable exercise directory crosses the host boundary, mounted read-only.
.PHONY: try
try:
	@set -e; mkdir -p .vitryc; folder=$$(mktemp -d .vitryc/release.XXXXXXXX); \
	cp examples/registry_agent.py "$$folder"; chmod 755 "$$folder"; chmod 644 "$$folder/registry_agent.py"; \
	echo "Editable agent: $$folder/registry_agent.py"; \
	exec docker compose run --rm --build --publish 127.0.0.1:8130:8130 \
	  --volume "$$PWD/$$folder:/agent:ro" --workdir /agent --entrypoint /bin/sh \
	  -e PYTHONPATH=/vitryc -e VITRYC_RUNNER_CONTAINER=1 \
	  -e VITRYC_TRACES_DB="/data/.vitryc/$${folder##*/}.sqlite3" studio -ec \
	  'env -u VITRYC_STUDIO_DSN -u VITRYC_ELECTRIC_URL python -B registry_agent.py; \
	   exec python -B -m src.studio --config /vitryc/vitryc.json start --port 8130 \
	   --db "$$VITRYC_TRACES_DB" --runner release-check=registry_agent:run'

PRIVATE := docker compose -f compose.private.yaml
REPO ?= vitro-dynamics/vitryc
WORKFLOW_ID ?= 471240882
.PHONY: self-host self-host-token self-host-stop verify-head review-pr

self-host:
	$(PRIVATE) up -d --build --wait
	@echo 'Open http://127.0.0.1:8129 and use make self-host-token in a private terminal.'

self-host-token:
	@test -t 1 || { echo "Use an interactive private terminal." >&2; exit 2; }
	@$(PRIVATE) exec -T studio python -c 'from pathlib import Path; from src.studio.api.app import Profile; print(Profile.load(Path("/data/workspace")).token)'

self-host-stop:
	$(PRIVATE) down

# Only the host uses GitHub credentials. Forward selected workflow metadata, never logs.
# Report on a fixed commit, never on a moving branch or an untrusted PR checkout.
review-pr:
	@set -eu; \
	case "$(WORKFLOW_ID)" in ''|*[!0-9]*|0*) echo 'Expected positive WORKFLOW_ID' >&2; exit 2;; esac; \
	case "$(REPO)" in */*) ;; *) echo 'Expected REPO=owner/name' >&2; exit 2;; esac; \
	case "$(REPO)" in */*/*|/*|*/|*..*|*[!A-Za-z0-9._/-]*) echo 'Expected REPO=owner/name' >&2; exit 2;; esac; \
	head=$$(git rev-parse --verify HEAD); \
	observation=$$(gh api --hostname github.com "repos/$(REPO)/actions/workflows/$(WORKFLOW_ID)/runs?head_sha=$$head&per_page=100" \
	  --jq '{total_count,workflow_runs:[.workflow_runs[]|{repository:{full_name:.repository.full_name},id,workflow_id,run_attempt,head_sha,created_at,status,conclusion,event}]}'); \
	printf '%s\n' "$$observation" | $(PRIVATE) exec -T studio python -B -m src.studio.ci_review \
	  --repository "$(REPO)" --workflow "$(WORKFLOW_ID)" --head "$$head" --pair --proposal "$${PROPOSAL-passed}"

verify-head:
	@set -eu; for n in "$(WORKFLOW_ID)" "$${RUN_ID:?Set RUN_ID}" "$${ATTEMPT:?Set ATTEMPT}"; do \
	  case "$$n" in ''|*[!0-9]*|0*) echo 'Expected positive workflow, run and attempt numbers' >&2; exit 2;; esac; \
	done; \
	case "$(REPO)" in */*) ;; *) echo 'Expected REPO=owner/name' >&2; exit 2;; esac; \
	case "$(REPO)" in */*/*|/*|*/|*..*|*[!A-Za-z0-9._/-]*) echo 'Expected REPO=owner/name' >&2; exit 2;; esac; \
	head=$$(git rev-parse --verify HEAD); \
	observation=$$(gh api "repos/$(REPO)/actions/runs/$$RUN_ID/attempts/$$ATTEMPT" \
	  --jq '{repository: {full_name: .repository.full_name}, id, workflow_id, run_attempt, head_sha, created_at, status, conclusion}'); \
	printf '%s\n' "$$observation" | $(PRIVATE) exec -T studio python -B -m src.studio.ci_review \
	  --repository "$(REPO)" --workflow "$(WORKFLOW_ID)" --head "$$head" \
	  --run-id "$$RUN_ID" --attempt "$$ATTEMPT"

build:
	docker compose build studio python

up:
	docker compose up -d --build
	@echo 'Studio is starting on http://127.0.0.1:8129 — run `make logs` to view the owner token.'

down:
	docker compose down

logs:
	docker compose logs -f studio

studio-sqlite:
	docker compose run --rm --no-deps --service-ports -e VITRYC_STUDIO_DSN= -e VITRYC_ELECTRIC_URL= studio

py:
	$(PY_RUN) $(CMD)

shell:
	docker compose run --rm --no-deps --entrypoint /bin/bash python

demo:
	$(PY_RUN) -m examples.devtools_fork_demo
	$(PY_RUN) -m examples.workflows

verify-math:
	$(PY_RUN) -m src.engine.rules.verify_policy_numeric

verify-replay:
	$(PY_RUN) -m src.engine.sdk.verify_replay_math
	$(PY_RUN) -m src.engine.sdk.verify_replay_live
	$(PY_RUN) -m src.engine.sdk.verify_guard_removal

config:
	$(PY_RUN) -m vitryc.commands.cli config --config "$(CONFIG)"

test-core:
	$(PY_RUN) -m unittest discover -s src/engine -t .

test-neural:
	$(PY_RUN) -m unittest discover -s src/neural -t .

test-studio:
	$(PY_RUN) -m unittest src/studio/test_electric_proxy.py src/studio/test_local_studio_e2e.py src/studio/test_recovery_drill.py src/studio/test_wal_prevention.py

test-web:
	docker compose run --rm --build test-web

test: test-core test-neural test-studio test-web

# Native developer path. The Docker targets above don't need a host venv.
PYTHON ?= python3
.PHONY: setup setup-core setup-integrations web try-native verify-studio pilot-example pilot-ai

pilot-ai:
	@HF_HUB_OFFLINE=1 .venv/bin/python -B -m examples.integrations.self_host_ai --checkpoint "$${CHECKPOINT:?Set CHECKPOINT to a local chat model directory}"

setup-core:
	$(PYTHON) -m venv .venv
	.venv/bin/python -m pip install -e .

setup-integrations: setup
	.venv/bin/python -m pip install -e '.[integrations]'

# A contradiction is the expected outcome for this intentionally failing fixture.
pilot-example:
	@rc=0; report=$$($(PRIVATE) exec -T studio python -B -m src.studio.ci_review --pair \
	  --repository fictional/shop --workflow 15 --head aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa \
	  < examples/evidence/actions-pair.json) || rc=$$?; \
	  printf '%s\n' "$$report"; \
	  test "$$rc" -eq 1 && printf '%s\n' "$$report" | grep -q '"reason": "contradicted"'

verify-studio:
	.venv/bin/python -B -m src.studio.devtools_journey
	.venv/bin/python -B -m unittest src.studio.test_recovery_drill src.engine.integrations.test_outcome_review src.studio.test_wal_prevention

setup: web
	$(PYTHON) -m venv .venv
	.venv/bin/python -m pip install -e '.[studio,dev]'
	@echo 'Run .venv/bin/vitryc studio from this checkout.'

web:
	cd src/studio/web && npm ci --no-audit --no-fund && npm run build

# Each investigation gets its own module and database. Never overwrite a source edit.
try-native: setup
	@set -e; mkdir -p .vitryc; folder=$$(mktemp -d .vitryc/release.XXXXXXXX); \
	cp examples/registry_agent.py "$$folder"; \
	echo "Editable agent: $$folder/registry_agent.py"; \
	echo "In DevTools, inspect published_build and compare both registry entries."; \
	cd "$$folder"; ../../.venv/bin/python registry_agent.py; \
	exec ../../.venv/bin/vitryc studio --port 0 --db runs.sqlite3 --runner release-check=registry_agent:run
