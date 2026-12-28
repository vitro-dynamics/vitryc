# Vitryc by Vitro Dynamics Limited · private source candidate

Reconstruct what an agent's evidence supported at a particular time. Try it with a fictional refund, locally, without a model account, database server or network call. This is a **read-only engineering preview**, not a payment gateway, fraud detector, arbitrary text fact checker or live authorization service.

This pre-publication package has no open-source license yet. Do not publish, redistribute or accept external contributions until the rights holder approves the release and license.

## Observe an application run

`python3 -B -m examples.evidence.capture` demonstrates the metadata-only SDK. Wrap work in `with observe("run-01", source="my-app") as run:` from `vitryc.capture`, use `with run.span("lookup", kind="tool"):` inside, and call `run.export()` after the outer block. Only explicit `submit` sends a capture to an optional, separately supplied loopback Studio. Do not use sensitive strings as labels. These timings and outcomes are not policy findings.

## Two minutes to replay a dispute

Use a maintained Python (3.11+ recommended) and Poetry 2.2.1. Build and install the engine from the extracted folder before running the examples:

```sh
python3 -m venv .venv
. .venv/bin/activate
poetry build -f wheel
python3 -m pip install --no-index --no-deps dist/*.whl
python3 -B run.py init review --use-case refund-dispute
python3 -B run.py --project review claim review/trace.json --contract refund-dispute-v1 --at 10 --known 10
python3 -B run.py --project review claim review/trace.json --contract refund-dispute-v1 --at 10 --known 12
python3 -B run.py --project review claim review/trace.json --contract refund-dispute-v1 --at 10 --known 15
```

The customer was told 4,200 cents. At time 10 there was an approval but no processor receipt (`unknown`). At 12 the receipt agreed (`clear`). At 15 the processor corrected the same transaction to 2,400 cents (`violation`). `at` fixes when the claim applied; `known` limits records to those available to the reviewer. Going back to 12 still gives `clear`. None of these results authenticates the record, proves actual settlement, or initiates an action. This toy policy is pinned to one order. Real use requires independent outcomes, stable identity, event-time semantics, access controls and a reviewed policy for your own domain.

```sh
python3 -B ci.py
python3 -B -m examples.review.task_playback
python3 -B run.py --help
```

To install in a fresh virtual environment, build with Poetry 2.2.1 (`poetry build -f wheel`) and install the resulting wheel using `python -m pip install --no-index dist/<wheel>.whl`. The installed `vitryc` command replaces `python3 run.py`. The core has no required third-party Python runtime dependencies. Node 18+ enables the separate portable verifier check; PyTorch enables optional probe tests. OpenSSH is optional for signed records. Use local trusted projects and private directories only. Do not enable network access or expose it as a service.

## Typed Python integrations

The distribution includes `py.typed`. Use `Vitryc` from `vitryc` and named result types from `vitryc.types`. The gate receipt is `vitryc.rules.gate.Receipt`. Use integer versions and cutoffs, not numeric strings. External JSON and adapter-specific facts remain dynamic; validate them at runtime. Task writes return a tagged result: only read `view` if `created` is true. An ungraded percentage is `None`, not zero.

```python
from vitryc import Vitryc
from vitryc.types import Document, Status

def check(client: Vitryc, trace: Document) -> Status:
    finding = client.verify(trace, contract="refund-dispute-v1", at=10, known=15)
    return finding["status"]
```

The optional GraphQL explorer belongs to the separate source lab, not Core. Installing this package does not start a network service. Run `python3 -B run.py --help` for the commands in this distribution.

## Review a claim against two reports

Run `python3 -B -m examples.review.report_scope` for a simulated stale revision, disagreement and missing source. Use the typed SDK directly in applications:

```python
from vitryc import Vitryc, review

def inspect(client: Vitryc, pin: str, request: review.Request,
            registry: review.Report, archive: review.Report,
            at: int, known: int) -> review.ReviewResult:
    return review.review(
        client, request, registry, archive, run="invoice-17", pin=pin,
        at=at, known=known, domain="math", claim="The total is 11 cents.",
    )
```

Initialize once with `Vitryc.init(path, use_case="report-scope")`. Review the policy and store `client.contract_pin(review.CONTRACT)` outside the evidence stream. Supply an authenticated request (customer, account, document, integer revision, YYYY-MM-DD date, unit) and independently authenticated reports containing those fields plus lifecycle and content. The host supplies occurrence and receipt times for this snapshot. Never derive the request or task from a report. Identical mistakes and duplicate sources are not detected.

A scope failure withholds both texts. Exact invoice, build threshold, dispatch, workflow and permit grammars can return `A` (support), `B` (contradiction) or `review` (unsupported). Other supported domains require manual review unless you supply a trusted `review.Checker`. Treat exceptions and disagreement as unresolved. Only `review.corroborate` and the model route of `review.prepare` can return report text. `review.verify_custody` separately replays authenticated structured swaps. These findings never authorize actions.

## Paired checks in CI

Run `python3 -B -m examples.evaluation.panel` to create `panel.json` using synthetic demo replies. It intentionally introduces a regression. Run `python3 run.py diagnose panel.json --html review.html` to inspect it. HTML embeds raw text; never publish it by default.

An independent reviewer uses `diagnose panel.json --pin` to freeze **everything except candidate measurements**, including the labels, both instructions, split assignments, conversation records, and baseline. Store the reviewed pin in the protected build configuration. Never accept a new pin from the same unreviewed change as the results. Run `diagnose panel.json --ci PIN` on the completed panel: 0 = all candidate answers exactly matched, 1 = regression or other candidate failure, 2 = invalid input or pin, 3 = missing evaluation or unfinished measurement unless a regression was found. This checks supplied results, not their provenance or completeness beyond the reviewed roster. Ordinary `diagnose` and `claim` report findings but do not gate on them. Passing tests never authorizes an external action.

The demo deliberately uses exact strings and a required record. For open-ended work use independent rubric-based review instead. The synthetic fixtures are not evidence of field accuracy. See SECURITY.md and CONTRIBUTING.md before handling data or proposing changes.

## Structured inputs

These functions are a separate path, not fallbacks for model-generated fields. Require a trusted adapter, complete history, matching subject, version and units. Invalid inputs raise `ValueError`; stop and request review. An empty ready set means the graph is complete, not permission to rerun a task. Multiple ready tasks are alternatives, not a priority order.

```python
from vitryc import review

records = {("A", "cleaning"): 90, ("B", "cleaning"): None}
assert review.verify_cents(records, subject="B", field="cleaning", claimed=90) is False
assert review.verify_cents(records, subject="B", field="cleaning", claimed=None) is True
assert review.verify_cents(records, subject="C", field="cleaning", claimed=None) is None
assert not review.build_allowed(105, bound="gt", limit=105)
assert not review.valid_on(25, start=21, duration=4)
tasks = {"assemble": set(), "inspect": {"assemble"}, "pack": {"inspect"}}
assert review.ready_steps(tasks, completed={"assemble"}) == ("inspect",)
```

The `verify_cents` lookup uses a (subject, field) key. A present key mapped to None explicitly records missingness; an absent key returns None (unknown). Compare the result by identity, not truthiness. Accept only nonnegative integer cents in one trusted currency. Select the **acceptance** bound `gt`, `ge`, `lt` or `le` outside the untrusted text. Windows use inclusive integer days: supply either `through` (the original last day) or `duration` (includes the start), then any `extension` in days. These functions check supplied facts, not their authenticity or completeness.

## Private playback packets

Run `python -m vitryc.commands.playback --help`. Supply an approved project and contract pin, run, occurrence and knowledge cutoffs, plus either a minimal trace or an explicit saved version. Use `export case.json` for a **new private file**. Retain the printed SHA-256 digest outside the packet. Never share with anyone not authorized to see the full history of visible facts, including superseded values and context. The separate offline Studio interface is not bundled with Core.

Use the same source and scope with `verify review.json --packet-pin RETAINED_DIGEST` to recompute the two findings recorded by a reviewer. The Python equivalents are `client.playback(run, source=trace_or_version, contract=key, pin=approved_pin, at=at, known=known)` and `packet.verify_review(receipt_bytes, pin=retained_digest)` on a freshly reconstructed packet. Only projected findings and selected scope are compared, not source authenticity, statement truth, reviewer identity, disposition or permission to act. Neither command writes back to the project.
