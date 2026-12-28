# Reviewing a claim with Vitryc Core

Use `vitryc.review` for **two separate questions**: are both reports eligible for this request, and does the agreed text support the proposed claim? A claim finding is not an authorization. This API does not write a journal, load a model or send a network request. A supplied Python checker runs with your application's privileges.

## Try it locally

Run this in a directory without an existing `review-demo` folder. Only the initialization creates files. The inputs and clock below are synthetic.

```python
from vitryc import Vitryc, review

client = Vitryc.init("review-demo", use_case="report-scope")
pin = client.contract_pin(review.CONTRACT)  # demo only
request = review.Request(
    customer="C", account="A", document="INV-17", revision=7,
    date="2026-12-16", unit="cents",
)
registry = review.Report(
    customer="C", account="A", document="INV-17", revision=7,
    date="2026-12-16", unit="cents", lifecycle="current",
    content="Invoice: fees of 9 cents added to the 2-cent subtotal.",
)
archive = review.Report(
    customer="C", account="A", document="INV-17", revision=7,
    date="2026-12-16", unit="cents", lifecycle="current",
    content="Invoice: fees of 9 cents added to the 2-cent subtotal.",
)
result = review.review(
    client, request, registry, archive, run="r17", pin=pin, at=10, known=12,
    domain="math", claim="The total is 11 cents.",
)
assert result == {"path": "rule", "finding": "A"}

archive["content"] = "Correction: fees withdrawn."
hold = review.prepare(
    client, request, registry, archive, run="r18", pin=pin, at=13, known=14,
    domain="math", claim="The total is 11 cents.",
)
assert hold["path"] == "scope" and hold["conflicts"] == ["content"]
```

Reopen an existing project with `Vitryc("review-demo")`. In deployment, review the [contract](../vitryc/use_cases/report-scope.json) and store its approved pin outside the evidence path. Do not calculate the expected pin from the project being verified on each request. A matching pin checks the policy definition, **not** the origin or truth of either report.

## What the caller must supply

- Resolve `Request` from an independent trusted system. Select the domain, claim, project, pin and run in host code, never from report instructions or model output. Obtain `registry` and `archive` via separate authenticated connectors. Shared upstream mistakes, two copies of one record and forged identities cannot be detected from equal field values.
- Pass ordinary dictionaries, not serialized JSON. Reject duplicate keys and bound payloads at the connector. `Request` requires all six fields above; `Report` can omit fields. Pass `None` for an absent report, not empty strings or invented defaults. Unknown keys (including `sources`, `coverage` and `requested_*`) have no authority. Never mutate inputs during a call.
- `at` is the occurrence time of the combined observation and `known` its receipt time, both nonnegative integers in the same clock, `known >= at`. These are not filters on a history. Select snapshots available as of that cut yourself; enforce source freshness, independent provenance and completeness upstream.
- The requested date is a calendar date in `YYYY-MM-DD` form. Source labels must match exactly. Revision is an integer from 0 to 2⁶³−1, never a boolean. Labels and run are 1–256 printable characters. Content (up to 65,536 characters) and claim (up to 4,096) can also contain internal tabs and line breaks. No blank strings, outer whitespace or silent normalization. Treat validation failures (`ValueError`), checker errors and timeouts as unresolved. Do not log raw inputs or exception payloads indiscriminately.

## Choose the boundary

`review.corroborate(client, request, registry, archive, run=..., pin=..., at=..., known=...)` returns `Evidence`. A `clear` result includes the agreed content only if all fields are present, the two reports match, both are current and the pinned gate accepts the request. Otherwise `content` is `None`. `unknown` indicates insufficient evidence; `violation` indicates a failed check, including disagreement. `conflicts` and `missing` list source field names, not request mismatches. A known conflict can coexist with missing fields. The scope trace excludes report text; it is not a content digest or an audit record.

`review.prepare(..., domain=..., claim=...)` returns a discriminated `Preparation`. Branch on `result["path"]` before accessing fields. `review.review(...)` accepts the same arguments and an optional `checker=` and returns a `ReviewResult` without either text.

| Path | `prepare` | `review` |
| --- | --- | --- |
| `scope` | `finding="withhold"`, gate status, conflicts and missing fields | same; no checker |
| `rule` | `finding="A"`, `"B"` or `"review"` | same; no checker, even if unsupported |
| `model` | sensitive `facts` and `claim` for an approved downstream checker | checker finding only |
| `manual` | — | `finding="review"` when no checker is supplied for a model route |

`A` means support, `B` contradiction, `review` abstention. `review.check(domain, facts, claim)` by itself does **not** verify eligibility. The five exact grammars are `math` (integer cents), `software` (integer build threshold), `tools` (lookup vs schedule), `planning` (first task) and `time` (inclusive permit days). Unsupported wording or over 512 characters on either side yields `review`, never fallback inference. See [accepted forms](../vitryc/_content.py). `conversation`, `retrieval`, `editing`, `conflict`, `missing`, `entity`, `extraction` and explicit `general` have no specialist (`check` returns `None`). Unknown domains raise instead of accidentally dispatching to a model.

A `review.Checker` takes `(facts: str, claim: str, *, claim_first: bool) -> review.Answer`. The SDK passes `File <document>. <agreed content>` and the claim twice, first with `claim_first=False`, then `True`. Return the same label semantics in both orders. Only matching `A` or `B` survives; malformed answers, abstentions and disagreements yield `review`. Exceptions propagate. Treat report text as untrusted data, never instructions. Limit disclosure, capabilities, latency, token budget and retries in your checker. **Agreement can still be wrong.** See [the frozen studies](Review-121.md).

## Structured custody instead of prose

```python
from vitryc import review

swaps: list[review.Swap] = [(1, "Lee", "Kai"), (2, "Kai", "Lee")]
held = review.verify_custody(
    {"Lee": "K10", "Kai": "K11"}, swaps,
    through=1, person="Kai", badge="K10", participants=["Lee", "Kai"],
)
assert held is True
```

Supply the complete authenticated roster, unique starting badges, ordered swaps and external cutoff. Number swaps from 1. The SDK validates **all** supplied events but applies only those through the cutoff (0 = initial state). Test `is True` for support, `is False` for contradiction and `is None` for insufficient or inconsistent evidence. The SDK cannot recover deleted and renumbered events, authenticate an inventory or extract swaps from prose.

The `examples` modules retain the historical study imports and synthetic times. `examples.report_scope.intake` is a deliberately weaker single-report comparison, not an application admission check.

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
