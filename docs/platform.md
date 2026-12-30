# Vitryc: fork an agent execution, then check the outcome

An agent recommends a release. Did it read the wrong build, misinterpret a correct record or act without enough evidence? Start with an instrumented recording. Keep that run intact, change one upstream answer in a branch and compare the downstream calls. Check both proposals against a record chosen independently of the agent. Finally change the actual code and run again without the override. A branch shows what happened in that trial; it is not a deployed fix.

## Pick the right entry point

| I need to… | Start here | What is not included |
| --- | --- | --- |
| Investigate a runnable agent | `make try` → DevTools → `release-check` → choose a step, edit the output, fork, compare and recheck. [Walkthrough](../README.md#debug-a-bad-release-recommendation) | This uses a scripted release agent, not hosted inference. |
| Instrument my own app | Install the SDK wheel in `dist/` or `make setup-core`. Use `trace`, `tool`, `ExecutionStore`, `fork_run`, `compare_runs` and the [evidence SDK](claim-review.md). | The wheel does not install Studio, a model, Neural Lab or a live provider. Full traces may contain prompts and tool payloads. |
| Rerun my own agent | [Register a trusted runner](../README.md#reopen-a-local-agent) and [bind a contract](experiments.md#bring-a-different-instrumented-agent). Compare edited vs unedited controls, model requests, execution paths and receipt recomputation. | An unregistered trace supports simulation, **not** live recomputation. Write guards protect correctly wrapped effects, not arbitrary application code. Use disposable environments. |
| Run a private service | [Single-node Studio](self-host.md): `make self-host`, `make self-host-token`. For Postgres and Electric development use `make up` instead. | No multi-tenant public service. Electric helps refresh Postgres revisions; executions stay in SQLite. |
| Try a local model | Run `make pilot-ai` below. Review prompts, raw replies and outcomes in the private instance. | No bundled weights, remote provider or unrestricted model endpoint. This exercise records runs but does not register the model for live forks. |
| Investigate neural internals | Open Studio → Neural Lab for the synthetic browser canvas. For real checkpoint experiments extract `dist/neural-lab/Vitryc-Neural-Lab.zip` from the private kit or build with `make neural-lab`. See [runner guide](../lab/neural/README.md). | Runs separately on approved local open weights. No access to proprietary model internals or implicit link to a Studio execution. Registry/boundary research commands require the full source tree. |

## Six real local model calls, without hosting weights inside Studio

Use a trusted Linux checkout or an extracted kit, Docker Compose and a private terminal. Use Python 3.12 or 3.13 and an already downloaded, authorized, local safetensors **chat** checkpoint with a chat template. Install the appropriate CPU build of PyTorch for the host first. The optional research requirements include the tested PyTorch and Transformers versions. Do not place weights inside the checkout or build context.

```sh
make self-host
make setup-core
.venv/bin/python -m pip install -r lab/neural/requirements.txt
make pilot-ai CHECKPOINT=/absolute/path/to/local-chat-checkpoint
```

The host loads the checkpoint once using `local_files_only=True`, `trust_remote_code=False`, safetensors and greedy CPU generation. It runs a private `docker compose exec -T` session. The container sends six short synthetic prompts to the host and accepts short text replies, not commands. The checkpoint directory is never mounted into Studio. The model folder's basename may appear as a trace label. No production credentials, customer data or external model endpoint are needed. Rebuild with `make self-host` if the image predates this command.

Refresh **DevTools**. Open `code`, `ops` and `financial` and inspect `local.chat`. The model sees partial signals, not the reference answer. The container checks the actual process exit code, restored file and net ledger value. Odd replies are saved as model output and normalized to `unknown`. See [workflow definitions](outcome-review.md). A stopped run may leave partial data; a second invocation creates new observations, not a resume.

Local validation: Qwen2.5-0.5B-Instruct supplied six replies on CPU. One proposal was supported, one contradicted and four withheld. All six persisted and their receipts recomputed through Studio after a container restart. This tests integration, not model quality. Separately, the extracted Neural Lab runner completed 300 decisions on pinned SmolLM2-135M-Instruct. The offline audit reproduced the finding `baseline_pattern_incomplete`; **no exchange was established**.

## What CI does, in three different senses

1. **Test Vitryc on every push and PR.** [Verify Vitryc](../.github/workflows/verify.yml) runs a Python/React job and a container job. The existing product job runs `python -B -m examples.devtools_fork_demo`. The fixture fails if the original is not rejected, the read prefix is not replayed, the wrapped refund write is not blocked, or the mocked branch does not finish as an approved re-execution. No payment is issued. `vitryc neural status` checks availability, not inference. Real checkpoint runs, user trials and the full recovery drill are not hosted CI gates.
2. **Test your agent inside your CI.** Keep a deterministic, sanitized fixture and registered runner in a trusted test environment. Record the baseline, fork one read, assert prefix replay and blocked effects, then check the branch decision against the independently pinned contract. Refuse drift, missing support, or simulations where re-execution is required. Run the example above locally before substituting your own runner. Do not give PR code production credentials, unredacted traces or live write access.
3. **Use CI as evidence about a commit.** `make review-pr` reads both current GitHub workflow events for local HEAD into private Studio. `make verify-head RUN_ID=… ATTEMPT=…` checks one nominated attempt. These are manually invoked, operator-trusted checks; neither installs a GitHub app, posts a status nor merges a PR. See [protocol, real historical results and limitations](ci-validation.md). For an isolated reviewer use the [separate template](../examples/evidence/github-review.yml), not a credentialed job that executes untrusted PR code.

## What still needs proof

The next platform test is an unfamiliar developer bringing a real agent, capturing an incident, producing a controlled fork, fixing the implementation and reproducing a supported decision without the override. Compare with that developer's existing investigation workflow. No buyer ROI, general root cause, autonomous prevention, production isolation or public license is established by these checks.
