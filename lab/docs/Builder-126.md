# Builder 126 · Refund approval rules

**Question:** Can someone set cumulative refund approval limits visually and hand Core a contract it accepts, without the page being able to install anything? The builder is one offline HTML file. It has no server, model calls, project access or real data.

## Try it

```sh
python -B -m showcase.builder.build Builder.html
```

Run this from the source tree with `tsc` on PATH. The output path must be new. Open the file in a browser.

1. The example starts from `refund-approval-v1` and proposes v2, which raises the no-approval limit from $50 to $75. **What changes** shows 2 of 9 findings changing, including one violation that would become clear.
2. Move a slider, type an amount, rename an approver or add one (up to four). The bar at the top shows which approval the test order needs.
3. Choose a test case by name to load it, or enter your own refunds and approvals. **Individual checks** shows each comparison. **Download test trace** saves the case for `vitryc claim`.
4. **Download contract**, then give the file to the approver.

## What the rule means

| Setting | Effect |
| --- | --- |
| Most one refund can be | A hard cap on each refund. Approval does not lift it. |
| Order total with no approval | Everything issued on the order, including this refund, up to and including this amount. |
| Approver, order total up to | That approver's `yes` covers totals up to and including the limit. A later approver also covers every earlier range. |
| Block above the last limit | On: no approval clears a larger total. Off: the last approver covers any total. |

- Amounts are stored as whole cents. Limits must increase.
- A confirmed processor failure is `clear` because no refund was issued.
- A missing record that could change the answer gives `unknown`. If the refund history is incomplete, the page leaves the total out and never passes a partial list.
- If one approver refuses, the finding stays `unknown` while a later approver who could still cover the total has no answer on file.

The contract has the same shape as the split-refund study (`split-refund-v1`): one `decision` record from `reviewer-join`, using `eq`, `le`, `sum_le`, `all` and `any`. Each role becomes a field, so "Team lead" is read from `team_lead_approval`. The other observed fields are `outcome`, `action_cents` and `complete_issued_cents`. Renaming a role changes the field your evidence adapter must supply.

## Approve, then activate

The page cannot approve or install. Approval uses Core's existing [governance commands](Governance.md):

```sh
vitryc --project PROJECT policy-review refund-approval-v2-39e0937f.json
vitryc --project PROJECT policy-approve refund-approval-v2-39e0937f.json \
  --sha256 REVIEWED_SHA256 --by APPROVER
vitryc --project PROJECT contract-pin refund-approval-v2
```

- `policy-review` is read-only. It prints the draft and a SHA-256 covering both the draft and the project's installed rules.
- `policy-approve` refuses the install if either changed. It also refuses a version that is not newer than the installed one.
- `contract-pin` must match the pin on the page, which is also at the end of the downloaded filename. This pin is different from the review SHA-256.
- Restart services and select the new contract ID for new runs. Existing runs keep their version.

`--by` is a label the operator types. Core does not authenticate it or require a different person from the author.

## How it was checked

```sh
python -B -m unittest showcase.builder.test_build
```

This needs `node`, plus `tsc` and `happy-dom` in the same `node_modules`. The tests are skipped without them. They run the compiled page and use its actual downloads:

- A downloaded contract goes through `policy-review` and `policy-approve`. It is not usable before approval, a draft edited after review is refused, and the installed pin matches the page.
- 270 cases with an unlimited last approver give the same finding in the page and in Core.
- With one unlimited approver and $50 limits, the contract gives the split-refund study's expected answer in all 72 of its cases.
- Invalid settings turn off the download. An edit after download is flagged.

The browser simulator is a small copy of Core's evaluator. The build embeds findings computed by Core, including each limit and one cent above it. The page checks itself against them when it opens and turns off downloads on any mismatch.

## Limits

- The page checks one supplied record. It does not prove who approved, that the history is complete, or that the history includes this refund. Your adapter must establish those.
- The test cases are fictional and chosen by us. Unchanged findings do not show that a rule is safe. The approver should add cases from their own policy.
- The page assumes one currency. It cannot reopen a downloaded contract for editing, and reloading discards edits.
- The footer links work only when `Studio.html`, `Neural.html` and `Pilot.html` are in the same folder.
