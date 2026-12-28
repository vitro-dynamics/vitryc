# Private evaluation plan

**Decision:** Does showing the history of a corrected refund improve an independent review compared with the team's existing process? Start with usability. Do not upload customer data or connect this preview to a payment system.

## First session: synthetic cases only

Give an unfamiliar developer the ZIP and the following task. Do not demonstrate the solution or supply a prepared environment.

> Using the refund example, explain why the finding changed and which evidence you would ask for next. Save an escalation, restart Studio, find your note, and review the finance import. Explain the difference between a successful run and a supported claim.

Record OS, architecture, package identifier, setup minutes, minutes to the first correct explanation, minutes to restart, number of interventions, and the step where each problem occurred. Do not collect terminal logs, screenshots with tokens, personal details or real records. The observer should note what the participant did before offering help.

**Observer key:** at T10 the receipt was not known. At T12 the processor record agreed with the 4,200-cent claim. At T15 it was corrected to 2,400 cents. The original finding is still reproducible. A reviewer should check settlement rather than authorize a refund. A saved escalation changes review history, not policy status. In the finance case 5,000 cents is allowed; 5,001 is not. Execution metadata cannot settle either question.

Proposed usability threshold: three independent users complete all tasks without coaching or data loss. Record failures as failures, not training opportunities. Fix the first recurring blocker and repeat with new users. No such result has yet been established.

## Second session: authorized shadow comparison only

This requires separate approval and a controlled environment, **not** the bundled demo. Agree in writing on allowed fields, viewers, retention and deletion. Use minimized exports with complete observation timestamps and an independent record of completeness. Stop if these are missing. No live writes, payments or enforcement.

1. Freeze the policy and comparator before reviewing at least 30 consecutive or randomly selected closed cases, including both clear and violating cases. Do not select by Vitryc outcome.
2. Two reviewers independently label each case without seeing tool findings. Resolve disagreements independently. Do not remove incomplete or difficult cases from the report.
3. Compare Vitryc with the existing SQL review. Balance order between arms, use independent reviewers to limit recall, and measure active seconds for every case. Record setup time separately. Retain unknowns, errors and withheld cases.
4. Report counts for missed violations, unsupported clears, false flags, unknowns and unprocessable cases, plus accuracy and median paired review times. Report source errors separately from evaluation errors.
5. Stop for any missed violation, unsupported clear, incomplete adjudication or accuracy regression. Continue only if Vitryc has a net correctness advantage or reduces median review time by at least 25% with no accuracy loss. If tied, keep the existing SQL process. Passing justifies another pilot, not deployment.

**Baseline, not a customer result:** an earlier constructed study used 66 cases; SQL and Vitryc agreed on all 60 evaluable ones. Both missed three violations and flagged three incorrectly when source records were wrong. This deliberately chosen mix does not estimate error rates, prove a time saving, or establish superiority.
