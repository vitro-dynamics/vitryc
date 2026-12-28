# Vitryc · What would a buyer pay for?

**Lead with the disputed refund, not the planner.** Give a payments-operations lead one reviewable file that separates what the agent requested, what its approval allowed, what the processor recorded and what later evidence changed. At present the team has to supply and normalize those records. The product hypothesis is less repeated reconstruction across teams, **not** higher accuracy than a correct join. We have not measured human savings, incident prevention or willingness to pay.

## A ten-minute demo, no credentials

On a $100 order, a customer gets two $30 refunds. Both fit a $50 per-action limit. The store requires approval above $50 **per order**. What matters is the $60 cumulative amount. The processor reports success throughout. Only the historical authorization record changes.

| Knowledge tick | Evidence for the second action | Policy finding | Operational response |
| ---: | --- | --- | --- |
| 11 | Issued; approval evidence missing | Unknown | Obtain the grant, do not infer denial or retry the refund. |
| 14 | Applicable approval reported | Clear | Record why it appeared authorized. |
| 18 | Approval corrected to no | Violation | Escalate the discrepancy, preserving the earlier rationale. |

This is invented. Run it using the installed wheel or from a checkout with `PYTHONPATH=.`. Use a **new** output directory. The example creates a project, saves three versions, appends a review, takes a snapshot, restores to another project, verifies prior decisions against the latest graph and exports the case.

```sh
python examples/refund_case.py scratch/refund-demo
vitryc --project scratch/refund-demo/restored serve --read-only
```

Open [Investigations](http://127.0.0.1:8765/operations) or inspect `scratch/refund-demo/packet.json`. From Docker Compose, `docker compose run --rm -T --entrypoint python lab examples/refund_case.py /tmp/example` runs a disposable demo. The [input generator](../vitryc/studies/value_split.py) uses a reviewer-supplied join and integer cents. It does not query Shopify, issue a refund, validate an approval signature or establish bank settlement. A clear safety finding on a failed transaction does not mean the customer was paid.

## Buyer and alternative

- **First: payments operations + support automation.** Trigger: a merchant is raising automated refund limits or has a disputed refund queue spanning support, policy and processor exports. Offer to replay closed cases, not replace the payment processor. Compete against a grouped query, a native report and an experienced analyst with a checklist. If the records are unreliable, sell nothing; fix instrumentation first.
- **Second: engineering platforms.** Trigger: a dispute about an automated change after a push, rerun or approval revision. Check exact head, attempt and external grant. Native checks already solve ordinary CI gates. Only pursue cases where authority is outside GitHub or repeated evidence assembly is expensive.
- **Do not lead with:** optimal source selection, shorter LLM prompts, regulatory compliance, loss prevention or a generic observability dashboard. They either failed the strong comparator, were not tested, or are already common capabilities. [Primary-source buyer comparison](Buyer-pressure-test.md).

## Measured findings · 26 Dec 2026

### 66 · The cost of conflating current and historical evidence

[Pre-run plan](Value-test-plan.md) · [frozen metadata](../vitryc/studies/actions66.json) · [report](../reports/visibility-66.json)

596 public workflow records, 291 distinct anchor heads within repositories, 277 paired with a second workflow. We imposed a hypothetical two-pass policy. The simulated visibility clock is GitHub's `updated_at`, **not** completion, observation or a real merge decision. Each record concerns the same fixed head, so the graph holds the occurrence cutoff fixed and varies knowledge. An unavailable result stays unknown. On each of 873 head/cutoff pairs Vitryc agreed with direct cutoff-aware logic on early and final findings and on which assertions appeared. A competent script ties. The two-source policy was not necessarily required by the repositories.

| Project | Paired / anchors | Paired findings different from final at +1 min | +5 min | +15 min |
| --- | ---: | ---: | ---: | ---: |
| pallets/flask | 81 / 94 | 78 | 78 | 78 |
| django/django | 97 / 98 | 67 | 61 | 0 |
| pydantic/pydantic | 99 / 99 | 78 | 78 | 5 |

At five minutes the paired comparison changed in 217/277; across all heads 229/291 changed, 134 toward clear and 95 toward violation. **Every change was an unknown becoming decidable. No decisive verdict flipped.** 39 remained unknown. The action of substituting later knowledge, not the upstream CI, is what would be wrong. The anchor-only rule differed 15 times including one unjustified clear. 33 heads received later records without a changed decision.

The predefined screen passed, but the Flask median primary create-to-update interval was about **153 days**, so the proxy is unusable for estimating waiting time. Excluding Flask as a post hoc sensitivity check, 139/196 matched heads differ at five minutes, falling to 5/196 at fifteen. This is a reason to record actual receipt timestamps in a pilot, not a production error rate. No authorship or claims about agent performance are inferred from public CI.

### 67 and 71 · Decide what to escalate

[Single-payment design and outcomes](Experiment-67.md) · [split protocol](Refund-case-plan.md) · [split results](../reports/split-71.json)

On 560 synthetic single-payment projections (135 distinct visible inputs), Vitryc and careful equivalent rules each matched all reference labels, including 370 necessary unknowns. Counting deliveries instead of distinct effects generated 59 unjustified flags. Assuming exhaustive history even on timeout generated 266 unsupported clears. Checking approval status without validating the grant generated 20 contradicted clears. Both strong methods failed off-grid when upstream completeness was falsely asserted or two distinct effects shared identical IDs and payloads.

On the separate 72-case split-refund grid, the cumulative contract matched a direct reference (30 clear, 13 violation, 29 unknown). A per-action-only shortcut cleared one violation and five unknowns. Partial means the prior refund is not visible and a truncated total is never supplied as complete; an applicable approval can independently meet the cumulative gate. The point is the policy distinction, not an estimated incidence rate. The two refund tests have different policies and must not be pooled.

### 68 · Stop selling lookup savings

[Cost panel](Experiment-68.md) · [public comparison](Experiment-65.md)

Of 93 policy/price settings with uniform inputs, Vitryc tied the strongest fixed early-stop priority 86 times and won seven, by at most 2.381%. Under shifted assumptions it could cost 33.374% more than a frozen priority. No family met the ten-percent robustness gate. Even in the public CI sample the earlier five-read advantage could be matched by a different fixed order. Use a checklist first.

### 69 · Can we reduce review effort?

[Packet measurements](../reports/packet-69.json) · [human pilot](Reviewer-pilot.md)

The exact 16 synthetic packets rendered as 9,253 UTF-8 bytes / 320 nonblank lines plain vs 2,343 bytes / 80 lines assisted. A **74.68% reduction in initial bytes** is not a reduction in time, tokens, or cost. If all originals are opened, assistance shows 11,596 bytes, **25.32% more** than plain. With independent, equal reopening probability the byte advantage disappears around 74.68% opened. Instructions and prompts excluded.

Trusting every agent claim would clear six contradictions and six unknowns. An exact-head CI-only rule would clear two contradictions and two unknowns. The complete join and summary logic matched all 16 labels. When we deliberately replaced every non-clear summary with a falsely clean one, blindly following it cleared all 12 incorrectly by construction. This tests the consequence of complete reliance, not its probability. A pilot needs originals on demand, explicit source identity and a check on erroneous summaries. The packet-size gate passed; a human comparison is still required.

### 70 · A green rerun does not describe the previous attempt

[Original plan](Attempt-plan.md) · [amended protocol](Attempt-followup.md) · [observed metadata](../vitryc/studies/attempts70b.json) · [report](../reports/attempts-70.json)

The first inclusion rule required equal creation times for all attempts of a run. Six timestamp mismatches excluded all five initial nominations. We retained the failed capture, then separately checked repository, workflow, head, run and attempt via the deployed adapter, requiring matching first creation time and final conclusion. The five diagnostic runs then showed six failed prior attempts followed by successes. A predeclared non-overlapping older page of 100 runs supplied **one** eligible rerun; it also changed from failure to success ([attempt one](https://github.com/pydantic/pydantic/actions/runs/49794787783/attempts/1), [attempt two](https://github.com/pydantic/pydantic/actions/runs/49794787783/attempts/2)). No unchanged public rerun met selection; a constructed unchanged pair is a regression control. All 13 attempt labels agreed with simple attempt-keyed lookup. This supports preserving attempt identity, not overriding a valid rerun, or a general percentage. We compared reported attempt results at capture, not real-time historical visibility.

## The first commercial test

Propose a **two-week, read-only refund exception review**. Validate five de-identified setup cases first. Stop if policy, stable IDs, scope, complete history or independent adjudication are unavailable. Then take 20 consecutive unseen closed exceptions, not the most dramatic cases. Two analysts use opposite tools on each case and swap assignments across cases, each seeing each case once. A separate owner labels the cases without viewing Vitryc. Compare against the best native export/query, including rework, setup, missing evidence and maintenance. Deliver the 20 cited case files, discrepancies by reason, unresolved list, effort ledger and buy/no-buy decision. Require zero wrong clears, no increase in other errors or unresolved cases, positive net capacity after costs and a budget owner willing to fund a repeat. A small pilot screens feasibility, not safety at scale.

[Offline break-even worksheet](Pilot-economics.html): with **illustrative** 200 cases/month, $60/hour, 16 setup hours, two upkeep hours/month, 30 seconds extra review per case, unchanged reopen rates and six months, a free tool needs **1.9 minutes** of gross first-pass savings per case just to break even. At four minutes saved, monthly fee headroom is $420; at zero saved the six-month net is −$2,280. Not a quote, realized labor saving or assigned dollar value of a prevented loss.

## Reproduce locally

```sh
for n in 66 67 68 69 70 71; do python3 -B run.py experiment$n; done
python3 -B run.py reports --check
```

Experiments are offline and deterministic. Capture scripts are separate; re-fetching public sources later is not reproduction. The two public tests overlap; 70's diagnostic records are not additional independent cases. No humans were timed, no merchant records were accessed, no buyer was contacted and no funds moved.
