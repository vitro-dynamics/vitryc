# Vitryc buyer pressure test · 26 December 2026

**Test refund exceptions first for willingness to pay. Use CI to test the review workflow, not as the first sales pitch.** A retailer can show whether support and finance repeatedly reconstruct the same disputed refund. In CI, ask why a required check and a short script would not end the investigation. Neither buyer is validated. The seven primary product docs below were checked on 26 December 2026; they describe capabilities, not incident rates, customer demand or measured savings.

## Refunds: sell a retrospective decision, not another refund button

**Buyer:** head of payments operations who owns the exception queue, with a support automation lead who can supply the policy and action history. **Trigger:** before raising an AI refund limit, finance asks which past orders exceeded delegated authority and which refunds actually succeeded. Ask to see the last closed escalation, who reconstructed it, how long it took and what they would do differently with the answer.

- [Gorgias refund controls](https://docs.gorgias.com/en-US/set-refund-caps-and-reasons-for-shopify-9404746) already provide caps, mandatory reasons and a 30-day export. The widget cap and reason requirement do **not** govern AI Agent. Its [Shopify actions](https://docs.gorgias.com/en-US/ai-agent-actions-make-changes-to-shopify-orders-757792) require a **per-refund** maximum for partial refunds; the whole-order action refunds the remaining balance. Check the enabled actions and fix their configuration first.
- [Shopify’s Refund reference](https://shopify.dev/docs/api/admin-graphql/latest/objects/Refund) explicitly says to check linked transaction statuses, not just the refund object. Where Stripe is the processor, [Stripe](https://docs.stripe.com/refunds) already reports failures via `refund.failed` and explains reversals. Use native alerts for failed payments; a processor result is not a customer bank statement.

**Test case, not an observed loss:** two $30 partial refunds on a $100 order each fit a $50 action limit. If the merchant separately requires approval above $50 **cumulative per order**, was the second authorized? Did both succeed? Report these answers separately. A missing approval record in an incomplete export is not proof that approval was absent. Preserve what was knowable at the second decision and show what later records changed.

**Walk away** if a grouped order query plus a policy checklist settles the queue, the issue is just a missing alert, or nobody can link actions, historical approvals and transactions reliably. Fix instrumentation before offering replay. Do not assume a widget export captures AI actions.

## Coding: challenge the incumbent on one disputed change

**Buyer:** platform engineering lead accountable for agent rollout. **Trigger:** a disputed change after a rerun or new push requires proving whether the exact candidate stayed within an external task approval, not merely whether the PR was mergeable.

- [GitHub rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) can require path-specific reviewers, dismiss stale approvals and pin a required check to an expected app. [Mergify conditions](https://docs.mergify.com/configuration/conditions) combine changed files, reviews and CI results. Use these for ordinary merge controls.
- The [GitHub Actions jobs API](https://docs.github.com/en/rest/actions/workflow-jobs) already exposes attempt-specific jobs and head SHAs. Compare against a script joining the approved base/head diff to those jobs under the team’s own rerun policy. A previous failure need not disqualify a later pass under that policy.

**Walk away** if there is no separate grant to reconstruct or the script answers it. If the question is *when the work executed*, require an independent witness; [Git dates and CI results do not prove it](Coding-timing.md). [Experiment 65](Experiment-65.md) used 153 reads versus 158 for fixed ordering, missed its target and measured no human time. The [invented-case reviewer exercise](Reviewer-pilot.md) is a rehearsal, not a comparison with the team’s tooling.

## Proposed offer: two-week, fixed-fee refund review

1. **Qualify before building.** Agree a fee, budget owner, one store, one policy and a minimum worthwhile time saving in advance. Ask the buyer to check five redacted cases locally for stable IDs, policy versions, timestamps and authoritative outcomes. No credentials, live actions or assumed connectors. Stop if reconstruction requires guessing.
2. **Compare on fresh work.** Freeze the rules and use the next 20 consecutive historical exceptions outside setup. Two reviewers each see each case once, one using the best native export/query and checklist, the other a manually mapped Vitryc packet. Swap roles across cases, balance order and give both the same source records. Have a third owner adjudicate independently, including legitimate unknowns.
3. **Deliver a case ledger and a buy/no-buy result.** Include cited decisions, missing evidence, later corrections, wrong clears, false alarms, unresolved cases and reviewer minutes including rework. Charge mapping, setup and upkeep against savings at the buyer’s observed volume. Continue only with zero wrong clears, no increase in other errors or unresolved cases, the agreed net saving and a funded repeat. Otherwise stop or keep the simpler query. This small trial tests feasibility, not a production safety rate or avoided loss.
