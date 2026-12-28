# Included from the Vitryc root. Keep historic module names local to lab commands.
LAB_COMPOSE = docker compose --project-directory . -p vitryc-lab -f lab/compose.yaml
LAB_PYTHON = PYTHONPATH="$(CURDIR)/lab:$(CURDIR)" poetry run python -B
.PHONY: setup-lab test-lab test-electric companions

setup-lab: PYTHON_GROUPS := studio,dev,lab,observer
setup-lab: setup-python

test-lab:
	$(LAB_PYTHON) -m unittest discover -s lab/tests
	$(LAB_PYTHON) -m unittest engineering.shadow.test_shadow engineering.shadow.test_packet engineering.electric.check_sandbox

# The sandbox relocates the interpreter. Use standalone CPython with Poetry's locked packages.
test-electric: studio
	@site=$$(poetry run python -c 'import sysconfig; print(sysconfig.get_path("purelib"))') && \
	PYTHONPATH="$(CURDIR)/lab:$(CURDIR):$$site" uv run --isolated --no-project --managed-python --python 3.12 \
		python -B -m engineering.electric.check_studio --live

.PHONY: neural-lab
neural-lab: src/studio/web/node_modules/.installed
	PATH="$(CURDIR)/src/studio/web/node_modules/.bin:$$PATH" $(LAB_PYTHON) -m showcase.neural.package

companions: src/studio/web/node_modules/.installed
	cd src/studio/web && npm run build -- --tools && STUDIO_TOOLS=1 npm test
	$(LAB_PYTHON) -m showcase.build_tools

.PHONY: lab-up lab-dev lab-down lab-check reports lab-demo smoke recheck observer audit-runtime audit-agent audit-models audit-readout audit-math audit-answers audit-resilience audit-validation audit-playback audit-diagnostics audit-tuning release-check

lab-up:
	$(LAB_COMPOSE) up --build -d --wait

lab-dev:
	$(LAB_COMPOSE) up --build --watch

lab-down:
	$(LAB_COMPOSE) down

smoke:
	$(LAB_COMPOSE) config -q
	$(LAB_COMPOSE) build lab
	$(LAB_COMPOSE) run --rm -T lab doctor
	$(LAB_COMPOSE) run --rm -T --entrypoint python lab examples/quickstart.py
	$(LAB_COMPOSE) run --rm -T --entrypoint python lab - < lab/tools/pilot_smoke.py

recheck:
	$(LAB_PYTHON) lab/tools/recheck_gx55.py

lab-check: smoke audit-tuning
	$(LAB_COMPOSE) run --rm --build dev sh -ec 'poetry check --lock && ruff check src/engine tests && python -m unittest discover -s tests/engine && python -m lab demo && python -m lab reports --check'

reports:
	$(LAB_COMPOSE) run --rm --build dev python -m lab reports

lab-demo:
	$(LAB_COMPOSE) run --rm --build lab demo

observer:
	$(LAB_PYTHON) -m lab experiment84

audit-math:
	$(LAB_PYTHON) -m tools.check_policy_math
	$(LAB_PYTHON) -m tools.check_policy_numeric
	$(LAB_PYTHON) -m tools.check_gate_math
	$(LAB_PYTHON) -m tools.assurance

release-check: audit-tuning audit-readout audit-intervention
	$(LAB_PYTHON) -c "import graphql" || { echo "Activate the locked lab environment first"; exit 1; }
	$(LAB_PYTHON) -m unittest discover -s lab/tests -p test_graphql.py
	poetry check --lock
	$(MAKE) core
	$(LAB_PYTHON) release/check_release.py dist/vitryc-$$(poetry version -s)-py3-none-any.whl $(RELEASE_FLAGS)
	$(LAB_PYTHON) -m release.check_types dist/vitryc-$$(poetry version -s)-py3-none-any.whl

.PHONY: audit-localization audit-intervention audit-transfer audit-robustness audit-domains
audit-domains:
	$(LAB_PYTHON) -m tools.model_checks.check_neural_129
	$(LAB_PYTHON) -m tools.model_checks.measure_126 audit
	$(LAB_PYTHON) -m tools.model_checks.measure_127 audit
	$(LAB_PYTHON) -m tools.model_checks.measure_128 audit
	$(LAB_PYTHON) -m tools.model_checks.hybrid_128 audit
	$(LAB_PYTHON) -m tools.model_checks.planning_125
	$(LAB_PYTHON) -m tools.model_checks.ledger_122 audit
	$(LAB_PYTHON) -m tools.model_checks.transfer_123 audit
	$(LAB_PYTHON) -m tools.model_checks.check_review
	$(LAB_PYTHON) -m tools.model_checks.agreement
	$(LAB_PYTHON) -m tools.model_checks.check_hybrid
	$(LAB_PYTHON) -m tools.model_checks.check_hard
	$(LAB_PYTHON) -m tools.model_checks.transfers --audit
	$(LAB_PYTHON) -m tools.model_checks.check_scope
	$(LAB_PYTHON) -m tools.model_checks.route --audit
	$(LAB_PYTHON) -m tools.model_checks.check_pairs
	$(LAB_PYTHON) -m tools.model_checks.check_intervals
	$(LAB_PYTHON) -m tools.model_checks.check_domains
	$(LAB_PYTHON) -m tools.model_checks.check_controls

audit-robustness:
	$(LAB_PYTHON) -m tools.model_checks.check_robustness

audit-transfer:
	$(LAB_PYTHON) -m tools.model_checks.check_transfer

audit-localization:
	$(LAB_PYTHON) -m tools.model_checks.check_exchange

audit-intervention:
	$(LAB_PYTHON) -m tools.model_checks.check_intervention --check

audit-readout:
	$(LAB_PYTHON) -m tools.model_checks.sweep --check

audit-tuning:
	$(LAB_PYTHON) -m tools.model_checks.tuning

audit-diagnostics: audit-tuning
	$(LAB_PYTHON) -m tools.model_checks.score | cmp - lab/reports/diagnostic-90/scores.json

audit-playback: audit-tuning
	$(LAB_PYTHON) -m tools.check_playback --check
	$(LAB_PYTHON) -m tools.check_sufficiency | cmp - lab/reports/sufficiency-89.json
	$(LAB_PYTHON) -m tools.check_graph_parity --check
	$(LAB_PYTHON) -m vitryc.pilot_metrics examples/evaluation/pilot-metrics.json

audit-validation: audit-tuning
	$(LAB_PYTHON) -m tools.check_orders
	$(LAB_PYTHON) -m tools.check_sources
	$(LAB_PYTHON) -m tools.check_invoices
	$(LAB_PYTHON) -m tools.check_agent_answers --check

audit-resilience:
	$(LAB_PYTHON) -m tools.check_resilience

audit-answers: audit-tuning
	$(LAB_PYTHON) -m tools.check_agent_answers --check

audit-models: audit-tuning
	$(LAB_PYTHON) -m tools.model_checks.audit

audit-agent: audit-tuning
	$(LAB_PYTHON) -m tools.check_qwen_report lab/reports/qwen-agent.json

audit-runtime:
	$(LAB_PYTHON) -m tools.check_vitryc_archive
	$(LAB_PYTHON) -m unittest discover -s tests/engine/observation -v
