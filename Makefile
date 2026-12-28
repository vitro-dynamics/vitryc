# Product targets. No Docker daemon or lab checkout needed for local development.
.DEFAULT_GOAL := help
PYTHON_GROUPS := studio,dev
CONFIG ?= $(if $(VITRYC_CONFIG),$(VITRYC_CONFIG),vitryc.json)
# Stable timestamps for the wheel and the independent source rebuild.
export SOURCE_DATE_EPOCH := 1577836800
.PHONY: help setup core web studio start tour demo test test-core test-web test-studio package

help:
	@echo 'make setup-core Install the editable Python SDK only'
	@echo 'make setup-integrations  Studio plus MCP, LangChain and LangGraph'
	@echo 'make setup     Python 3.12 + Poetry and locked frontend dependencies'
	@echo 'make demo      Run three offline workflows, no account or database service'
	@echo 'make core      Build the Python SDK wheel only'
	@echo 'make web       Compile the React client only'
	@echo 'make studio    Compile the client and check the Studio environment'
	@echo 'make config    Validate and show vitryc.json (override with CONFIG=...)'
	@echo 'make check-integrations  Check the bundled GitHub Actions and JSON exports'
	@echo 'make start     Run the local workspace'
	@echo 'make tour      Generate the standalone synthetic HTML tour'
	@echo 'make test      Or choose test-core, test-web or test-studio'
	@echo 'Docker: docker compose build core | web | studio'

.PHONY: config check-integrations
config:
	poetry run vitryc config --config "$(CONFIG)"

check-integrations:
	poetry run vitryc check-actions examples/evidence/actions-run.json --config "$(CONFIG)"
	poetry run vitryc check-json examples/evidence/events.json --config "$(CONFIG)"

.PHONY: setup-python setup-core setup-integrations
setup-integrations: PYTHON_GROUPS := studio,dev,integrations
setup-integrations: setup
setup-core: PYTHON_GROUPS := dev
setup-core: setup-python

setup-python:
	poetry env use 3.12
	poetry check --lock
	poetry sync --only $(PYTHON_GROUPS) --no-root
	poetry run python -m pip install --no-build-isolation --no-deps --no-index -e .

setup: setup-python src/studio/web/node_modules/.installed

core:
	poetry run python -B -m release.build_wheel

demo:
	poetry run python -B -m examples.workflows

src/studio/web/node_modules/.installed: src/studio/web/package.json src/studio/web/package-lock.json
	cd src/studio/web && npm ci --no-audit --no-fund
	@touch $@

web: src/studio/web/node_modules/.installed
	cd src/studio/web && npm run build

studio: web
	poetry run python -B -m src.studio --help >/dev/null

start: studio
	poetry run python -B -m src.studio --config "$(CONFIG)" start

tour: studio
	poetry run python -B -m src.studio.tour
	@echo 'Open src/studio/assets/Tour.html'

test-core:
	poetry run python -B -m unittest discover -s tests/engine

test-web: web
	cd src/studio/web && npm test

test-studio: studio
	poetry run python -B -m unittest discover -s tests/studio

test: test-core test-web test-studio

package:
	poetry run python -B -m release.package_studio dist/$(shell git rev-parse --short HEAD)

-include lab/Makefile
