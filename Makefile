# Vitryc — Developer Tools for AI Agents
.DEFAULT_GOAL := help
PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
CONFIG ?= $(if $(VITRYC_CONFIG),$(VITRYC_CONFIG),vitryc.json)
export SOURCE_DATE_EPOCH := 1577836800

.PHONY: help setup setup-core web test test-core test-web test-studio up down studio config check-integrations demo core

help:
	@echo 'make setup       Create .venv, install vitryc editable, and build Studio web assets'
	@echo 'make setup-core  Create .venv and install the zero-dependency Python SDK only'
	@echo 'make web         Type-check and build the React Studio client'
	@echo 'make up          Start local Postgres 16 + Electric Sync (https://electric.ax/)'
	@echo 'make down        Stop local Postgres + Electric Sync containers'
	@echo 'make studio      Launch local Vitryc Studio (SQLite standalone or Postgres + Electric)'
	@echo 'make demo        Run offline verification & Fork/Replay workflows'
	@echo 'make test        Run all core, Studio API, and web client tests'
	@echo 'make core        Build the reproducible zero-dependency Python SDK wheel'

.venv/bin/python:
	python3 -m venv .venv
	.venv/bin/python -m pip install -q setuptools

setup-core: .venv/bin/python
	.venv/bin/python -m pip install -q --no-build-isolation --no-deps -e .

setup: setup-core src/studio/web/node_modules/.installed

src/studio/web/node_modules/.installed: src/studio/web/package.json src/studio/web/package-lock.json
	cd src/studio/web && npm ci --no-audit --no-fund
	@touch $@

web: src/studio/web/node_modules/.installed
	cd src/studio/web && npm run build

up:
	docker compose up -d

down:
	docker compose down

studio: web
	$(PYTHON) -B -m src.studio --config "$(CONFIG)" start

config:
	$(PYTHON) -B -m vitryc.commands.cli config --config "$(CONFIG)"

check-integrations:
	$(PYTHON) -B -m vitryc.commands.cli check-actions examples/evidence/actions-run.json --config "$(CONFIG)"
	$(PYTHON) -B -m vitryc.commands.cli check-json examples/evidence/events.json --config "$(CONFIG)"

demo:
	$(PYTHON) -B -m examples.workflows

core:
	$(PYTHON) -B -m release.build_wheel

test-core:
	$(PYTHON) -B -m unittest discover -s tests/engine

test-web: web
	cd src/studio/web && npm test

test-studio:
	$(PYTHON) -B -m unittest tests/studio/test_electric_proxy.py tests/studio/test_local_studio_e2e.py

test: test-core test-studio test-web
