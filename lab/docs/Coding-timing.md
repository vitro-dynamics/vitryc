# Coding approval timing · v0.8

`vitryc coding` answers the question selected by the **reviewer's approval**, not by the worker or an available timestamp. `status` is the conjunction of timing, Git scope and required checks. `execution_status` is just the finding about the actual execution time; it cannot be inferred from a Git date. A known violation still wins over missing evidence.

## Default: did the approved change execute in time?

Use `approval.timing_basis: "execution"` (also the default). The action here is creation of the candidate head from the approved base for this task. It is **not** every preceding edit, test execution, push, merge or deployment. To check another action, collect evidence for that action under a separate policy.

Use nonnegative integer epoch seconds on a common time scale. The required predicate is

```text
approved_at <= executed_at < expires_at
executed_at <= claim.reported_at
```

Approval after the completion report is a timing violation even without a clock receipt. The graph retains concurrent scope and check failures. Approval takes effect at the named second; expiry is exclusive. This does not establish strict ordering within a second. `approval.expires_at` omitted or null means **no expiry in the grant**, not an unknown deadline. Reject an incomplete grant before admission; do not discard an expiry. The report is only a consistency bound, never evidence of execution. Reviewer observations and the completion report may arrive after expiry.

Supply one top-level `execution` receipt, for example (illustrative data, **not** a GX-55 receipt):

```json
{
  "source": "reviewer-execution",
  "task": "change-17",
  "base": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "head": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "executed_at": 105,
  "observed_at": 140
}
```

The task and base must match the approval; the head must match the claim. `observed_at` is when the reviewer acquired the receipt, not the action time. It cannot precede `executed_at`. The delivery graph starts at report time with a required `timing` gate. Evidence enters at the later of report and observation, not retroactively at execution. A missing or null receipt, missing or null execution time, wrong source or mismatched identifiers leaves the gate unknown. Neither the Git collector nor a passing check fills that gap. Old bundles without timing evidence therefore no longer clear by default.

**Trust boundary.** This offline adapter verifies consistency, not signatures, issuer identity or clock integrity. Before constructing a bundle, independently authenticate the complete grant (including timing basis and expiry), worker assignment, repository, reviewer observations and test configuration. Admit `reviewer-execution` only from a reviewer-controlled monitor that actually witnessed that action and binds it to the task and exact revisions with a trustworthy clock. Enforce repository identity and unique assignment outside this single-repository format. Withhold ambiguous or conflicting evidence for adjudication. Do not relabel a worker timestamp, a server's first sight of an existing commit, or a Git date as an execution receipt. A fabricated matching JSON object can fool the lab.

## GX-55: what does the Git object say?

The original trial has no independent execution clock. `vitryc/integrations/coding.json` explicitly selects the narrower `approval.timing_basis: "git-committer"`. This asks whether the exact reviewed commit's **committer field** is in the approval window and no later than the report. It requires `repository.committer_at` from the base/head-matched `reviewer-git` comparison. It never accepts an execution receipt in this mode. The graph and run ID name the basis, so this is a different review from the default one.

In a Git clone containing the original objects, reproduce the evidence with:

```sh
base=a8b2d56dad9ecd1e7222b2fd0db96ff4202d209d
head=40f73326977dbad5a2ce6d718bfc33ae5240e7a8
git --no-replace-objects show -s --format='%H %P %ct' "$head"
python3 tools/observe_git.py "$base" "$head"
vitryc coding vitryc/integrations/coding.json
```

The head has the approved base as its sole parent. `%ct` is `1798277161`, between approval `1798277103` and report `1798277228`. No expiry was specified. The structured Git comparison in `trials/GX-55/git.json` did not include `%ct`; this replay adds it from that same object at the reconstructed comparison intake `1798277369`. This is a retrospective metadata check, not an assertion that the original collector logged that field or the original approval specified this policy. A fresh collection has a new `observed_at`. Historical trial files are unchanged.

The net paths, nominated check and metadata predicate are **clear**. Actual execution timing is **unknown**: the committer can choose `%ct`, even though the reviewer can independently read its exact value. A timestamp before approval would violate the metadata predicate, not prove unauthorized work. To ask the stronger question, change the basis to `execution` and omit `execution` until independently witnessed evidence is available. The same Git and test evidence alone then yields `unknown`.
