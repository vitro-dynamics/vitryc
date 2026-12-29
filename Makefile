# Vitryc — Docker-first Developer Tools for AI Agents
# Local Python, Studio, Postgres 16, and Electric Sync (https://electric.ax/) all run in Docker.
.DEFAULT_GOAL := help
CONFIG ?= $(if $(VITRYC_CONFIG),$(VITRYC_CONFIG),vitryc.json)
PY_RUN := docker compose run --rm --no-deps python
export SOURCE_DATE_EPOCH := 1577836800

.PHONY: help build up down logs studio studio-sqlite py shell demo verify-math verify-replay test test-core test-studio test-web config

help:
	@echo 'make build          Build the local Python + Studio Docker images'
	@echo 'make up             Start Postgres 16 + Electric Sync + Vitryc Studio (http://127.0.0.1:8129)'
	@echo 'make down           Stop all containers'
	@echo 'make logs           Tail Studio, Postgres, and Electric logs (shows owner token)'
	@echo 'make studio-sqlite  Run Studio standalone in Docker using SQLite (no Postgres/Electric)'
	@echo 'make py CMD="..."   Run any Python command inside the local Python container'
	@echo 'make shell          Open an interactive bash shell inside the Python container'
	@echo 'make demo           Run the Fork & Replay + offline workflows demos in Docker'
	@echo 'make verify-math    Run lab formal policy math checks in Docker'
	@echo 'make verify-replay  Check Fork & Replay against its model and a live Studio in Docker'
	@echo 'make test           Run all engine, Studio API, and web tests in Docker'
	@echo 'make setup          Native editable Studio with SQLite (Python 3.12, Node 24 + npm)'
	@echo 'make web            Install and build the Studio web client only'
	@echo 'make try            Set up Studio and investigate a stale build recommendation'

# Native developer path. The Docker targets below don't need a host venv.
PYTHON ?= python3
.PHONY: setup web try

setup: web
	$(PYTHON) -m venv .venv
	.venv/bin/python -m pip install -e '.[studio,dev]'
	@echo 'Run .venv/bin/vitryc studio from this checkout.'

web:
	cd src/studio/web && npm ci --no-audit --no-fund && npm run build

# Each investigation gets its own module and database. Never overwrite a source edit.
try: setup
	@set -e; mkdir -p .vitryc; folder=$$(mktemp -d .vitryc/release.XXXXXXXX); \
	cp examples/registry_agent.py "$$folder"; \
	echo "Editable agent: $$folder/registry_agent.py"; \
	echo "In DevTools, inspect published_build and compare both registry entries."; \
	cd "$$folder"; ../../.venv/bin/python registry_agent.py; \
	exec ../../.venv/bin/vitryc studio --port 0 --db runs.sqlite3 --runner release-check=registry_agent:run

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
	$(PY_RUN) -m lab.verification.check_policy_numeric

verify-replay:
	$(PY_RUN) -m lab.verification.check_replay_math
	$(PY_RUN) -m lab.verification.check_replay_live
	$(PY_RUN) -m lab.verification.check_guard_removal

config:
	$(PY_RUN) -m vitryc.commands.cli config --config "$(CONFIG)"

test-core:
	$(PY_RUN) -m unittest discover -s tests/engine

test-studio:
	$(PY_RUN) -m unittest tests/studio/test_electric_proxy.py tests/studio/test_local_studio_e2e.py

test-web:
	docker compose run --rm --build test-web

test: test-core test-studio test-web
