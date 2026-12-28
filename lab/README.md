# Vitryc lab

This is a folder in [Vitryc](../README.md), not another Python project. Run commands **from the repository root**. The product does not need these files.

| If you need | Look in |
| --- | --- |
| Historical experiment inputs and logs | `research/experiments/` |
| Saved measurements and frozen plans | `reports/` and `trials/` |
| Experimental Python implementations and payment fixtures | `studies/`, `payments/`, `bridge.py` |
| Historical GraphQL interface | `dashboard/` |
| Study designs, outcomes and pilot guides | `docs/`, [experiment index](EXPERIMENTS.md) |
| Evaluators and tests | `tools/`, `neural_lab/`, `tests/` |
| Optional integration exercises | `engineering/` |
| Offline companion pages | `showcase/` |

```sh
make setup-lab      # same Poetry environment, including observer dependencies
make test-lab       # studies, shadow review, sandbox checks
make audit-domains  # replay the saved model evidence; no new inference
poetry run python -m lab reports --check  # compare saved workbench reports
make companions     # optional offline tools; make web restores the ordinary UI
```

Run `make neural-lab` for a standalone interactive page and the separately packaged Python runner, or use **Connect → Offline tools → Neural lab** after `make companions`. Double-click `dist/neural-lab/Neural.html` for the guided one-minute test and offline synthetic **Canvas** runs. For real models or automatic saved run folders, extract the full ZIP, run `python3 start.py` and open the printed address. The runner supports the built-in synthetic cue model and explicitly registered local checkpoints. See [runner instructions](neural_lab/README.md). Open **Playground** to change channel weights, run the synthetic exchange test and reopen earlier configurations. Download `study.json` and run `python -m neural_lab score study.json results01` from the extracted kit for independent scoring. **Prompt designer** instead prepares `panel.json` for `check`, `run` and `audit` using your own local model. These two files are different protocols. No prompts are sent to a provider.

In **Layer sweep** and **Run comparison**, read the replay chain from the bottom up. Each row is a finish record for the selected prompt, not an agent thought. Orange blocks used donor attention keys and values at the reminder token. Select a row or use ↑/↓; the slider inspects a block. **All attempts** includes the other measured intervals for this prompt. The log line, score vector and UTC finish time are in **Prompt and attempt record**. Missing conditions are never interpolated. Export distinguishes the inspected attempt from the interval assessment.

`make test-electric` (also `sh studio.sh check --live`) requires the full checkout, Linux x86-64, bubblewrap and uv. After `make setup`, run `uv python install 3.12` once to cache a standalone interpreter. Only this check uses uv to run Python: the sandbox cannot relocate `/usr` or `/usr/local`. It still uses the packages installed from `poetry.lock` and does not change your Poetry interpreter.

`make lab-up` is the older lab dashboard, not Studio. The historical observer Compose file uses `docker compose -f lab/compose.research.yaml` and the root lockfile.

Keep new work in the product if it ships. Put experimental work here. Older commands in [archival notes](ARCHIVE.md) predate the move: historical data paths are relative to this folder, not the product root. `lab/Makefile` provides the module search path for the original runners. `vitryc` here is a relative link to the one Core package, not a copy: the shadow study hashes both its own files and Core using their historical relative names. Don't edit or regenerate evidence just to accommodate a path change.
