# Vitryc

**Fork the run. Test the fix.**

Vitryc is a local-first debugger for AI agents from Vitro Dynamics Limited. Record a run, replace one suspect tool result and see what the agent tries next. Then remove the override, rerun the implementation and check the decision against a separate record.

[64-second film](docs/Vitryc-Fork-the-run.mp4) · [Studio walkthrough](docs/Vitryc-Studio-Walkthrough.mp4) · [Buyer brief](docs/Vitryc-Sales-Brochure.pdf) · [Field guide](docs/Vitryc-Field-Guide.pdf) ([offline HTML](docs/Vitryc-Field-Guide.html))

## First investigation

From an authorized checkout with Python 3.10+ and Node 24, run:

```sh
make setup
.venv/bin/vitryc dev --port 0
```

Open the printed local URL. Keep the owner token private. In **DevTools → release-check**, the agent recommends `promote` because it read the first entry in the registry history. The later entry disagrees.

1. Select `published_build`, fork from that step, and replace its output with `"build-99"` including the quotes. Run the comparison. Expect `hold` instead of `promote`.
2. In the **editable copy** printed by the command, change `history[0]` to `history[-1]`. Save it.
3. Choose **Recheck current agent**. The new run should still say `hold`, this time without an override. The original remains available for comparison.

No model key or production account is required. The inputs are scripted. For a new exercise, pass `--db` with a new path. With Docker Compose, use `make try` instead. For an empty private Studio, use `make self-host`. See [setup and self-hosting](docs/quickstart.md).

## Try the SDK without Studio

Run `make setup-core` if you skipped `make setup`. This Python example uses the importable offline refund agent, a disposable store and the default guard. No refund is sent.

```sh
.venv/bin/python - <<'PY'
from contextlib import closing
import vitryc
from examples.devtools_fork_demo import agent

with closing(vitryc.ExecutionStore()) as store:
    with vitryc.trace("refund", store=store) as original:
        original.set_decision(agent())
    fork = vitryc.fork_run(
        store, original.run.id, agent_fn=agent, from_span="retrieve_policy",
        overrides={"retrieve_policy": {"output": {"excerpt": "Approve up to 5000 cents."}}},
    )
    print(original.run.decision, fork.spans[-1].name, fork.status)
    assert fork.status == "blocked" and fork.spans[-1].name == "issue_refund"
PY
```

The agent tried to issue a refund. This does not establish that it should have done so. `python -m examples.devtools_fork_demo` also runs a branch with an explicit mock response. For TypeScript, see the [SDK and Vercel AI middleware](src/sdk/) and [integration guide](docs/integrations.md).

## Choose a workflow

```sh
.venv/bin/python -m examples.investigate .vitryc/investigations
.venv/bin/python -m examples.domains.canary_replay --out .vitryc/canary
.venv/bin/python -m examples.domains.canary_replay --check .vitryc/canary
```

Use fresh output folders. The first command records original, unchanged, edited and freshly corrected recommendations, checks a wrapped write separately and saves replayable evidence and receipts. All examples are synthetic.

| Team | Question | Evidence |
| --- | --- | --- |
| Engineering | Did the approved build actually ship? | CI attempt and package downloaded from the fixture registry |
| Support | Did the processor confirm the full $42? | SQLite approval and revised $24 receipt |
| Finance | Is the proposal within the inclusive $50 limit? | CSV correction from $50.00 to $50.01 |
| SRE | Would a global observation change the rollout? | Regional and global error rates, with late, absent and wrong-window controls |

[Domain exercises](docs/extending.md) · [Controlled experiments](docs/experiments.md) · [Pilot protocol](docs/validation.md) · [Sales copy](docs/Vitryc-Sales-Copy.md) · [Market positioning (internal)](docs/Vitryc-Market-Positioning.pdf)

## Neural Lab

Open **Neural Lab** from Studio or build the offline kit with `make neural-lab`. The offline page opens on **Results**, with the two recorded checkpoint studies. **Simulations** contains separate teaching examples. **Canvas** can run paired interventions on local open weights with a separately registered checkpoint. **Results** separates discovery, replication, controls and changes outside the selected blocks. Closed model APIs do not expose these activations.

On pinned Qwen3-14B, blocks 16–23 reproduced the historical exchange on all 24 target directions. The default transfer study also moved all 24, **but failed two controls**. The latter is not a pass. Compare both under **Results** or audit the saved scores locally.

[Run or audit an intervention](src/neural/README.md) · [Technical guide](docs/Vitryc-Internal-Math-to-Logic-Guide.pdf) · [Semantics](docs/semantics.md)

## Boundaries

- Matching reads can reuse recorded results. The default guarded Python fork blocks wrapped tools not marked `read`. This is not a sandbox: unwrapped operations, mislabelled tools and external services can have real effects. Use trusted agents and isolated test accounts.
- Local storage does not prevent hosted calls or configured log sinks from sending data. Treat recordings and exports as sensitive.
- A controlled comparison identifies a lead, not a unique cause. A receipt checks a calculation against supplied evidence, not the truth of the source. Missing evidence can leave the decision unknown.

[GraphQL](docs/graphql.md) · [Python core](src/engine/) · [Studio](src/studio/) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
