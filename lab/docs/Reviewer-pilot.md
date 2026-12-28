# Experiment 64 · Reviewing coding-agent changes

This kit times people as they decide whether a coding agent's change met its approval. It compares two ways of showing the same evidence. **It ships with no participants and no human results.** All cases are invented.

## First four-person block

Use four independent consenting reviewers, one session each; never use a participant twice in the block. Do not coach or share answers. From the extracted project, run `docker compose build lab` once. Run `sh tools/reviewer.sh 4` for the first reviewer, then use 5, 6 and 7 for the other three. The launcher refuses to replace a session. It stores anonymous JSON under scratch/reviewer-pilot. Collect only intended pilot files on the same private machine. Run `sh tools/reviewer.sh summary` for the group report.

With a native installation use `vitryc pilot-summary session-4.json session-5.json session-6.json session-7.json`. For a larger preassigned design use --first-seed and --count, both multiples of four. The scorer validates each assignment and recomputes scores rather than trusting embedded summaries. Negative deltas favor assistance. The paired median is withheld unless all assigned sessions reached correct final answers including rework. Setup-adjusted results require measured setup for everyone. Check wrong clears and unresolved sessions before discussing timing. No claim that files identify humans or prove independent completion. Four sessions are a feasibility test, not evidence of general value.

## Run a session

```bash
docker compose run --rm -T lab pilot --seed 4 > pilot-4.json
```

Prompts appear in the terminal and JSON goes to the file. Give each consenting participant their own seed. Use consecutive seeds in blocks of four, starting at a multiple of 4, so each block balances case variant and workflow order. Do not enter names or real repository data.

1. The operator enters measured setup minutes for plain and assisted, or presses Enter if they were not measured.
2. The participant presses Enter to start each case, then answers `clear`, `violation` or `unknown`.
3. `skip` abandons a case. `quit` ends the session and still writes the report. Prefer `quit` to Ctrl-C, which can stop the container before the file is written.
4. Missed cases are returned once at the end, and that time is charged to the workflow that produced the miss.

`vitryc experiment64` prints the protocol, not results.

## Decision rule

| Finding | Evidence |
| --- | --- |
| Violation | A repository record for the approved base and expected head lists a path outside the allowed set, or a required check has a failed CI receipt for the expected head. |
| Unknown | No violation is proven, but the matching repository record or a passed receipt for any required check is missing. |
| Clear | Every changed path is allowed and every required check passed on the expected head. |

A record or receipt for another commit does not count. The agent's claim is never proof. If one required check has both a failed and a passed receipt for the same head, the failure stands. With real Git data, list changed paths without rename detection (`git diff --name-only --no-renames`) so that the old and new paths both appear.

## Design

Each participant reviews 16 cases: eight matched pairs, one case per pair in each half of the session. Within a pair, one case is plain and the other is assisted.

- **Plain** shows the whole packet as readable text: approval, changed paths, CI receipts and the agent's claim.
- **Assisted** shows the paths outside approval and the result of each required check. It suggests no finding. Typing `evidence` opens the whole packet while the clock runs.

**Prediction:** assisted review takes less total time with no wrong clear answers, and no more wrong violation or wrong unknown answers than plain review. Longer total time, a failed guardrail or more unfinished assisted cases count against it.

## Reading the report

- All 16 assigned cases appear, including abandoned and unreached ones.
- `seconds` runs from display to answer. `rework_seconds` covers the returned case. Accuracy uses first answers only.
- Time differences are assisted minus plain, so a negative number means assisted was faster. They stay null unless every case ends correct, so that quitting early cannot look like time saved. Observed totals are always shown.
- `guardrail_held` is null if any first answer is missing.
- `break_even_cases_at_this_pace` divides the extra setup time by the time saved per case. It is null if setup was not measured, no time was saved or the guardrail failed.

Report how many sessions had null differences beside any average of the others. Dropping them silently would favor whichever workflow people abandon.

## What this cannot show

- Eight invented families reused by everyone are not a sample of real changes. One block of four participants tests the procedure, not the prediction.
- The plain arm is a text packet, not your team's pull-request page. Savings here may not carry over.
- The summary is computed correctly in every case. Reliance on a wrong or incomplete summary is untested.
- The kit does not authenticate receipts, check that the tests themselves were unchanged, or judge code quality.
- Returning a case hints that the first answer was wrong, so rework measures cost, not independent accuracy.
- Answers are unattested. Label scripted or model-run sessions and keep them apart from human ones.

To test real value, repeat this with a team's closed changes and its current review tool as the plain arm. Have two people set the labels in advance, include cases where the summary is wrong, and measure setup from integration logs.
