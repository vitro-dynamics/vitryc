# CI review: internal validation record

**Question:** When someone says both Vitryc verification runs passed for a commit, what can we substantiate? A successful job, a successful workflow run and a complete push/PR pair are different claims.

## What we observed

On December 29, 2026 (US Central) we took a private snapshot of all **76** `Verify Vitryc` workflow runs then returned by GitHub for this repository, through `3599d80`. All were first attempts. They covered **46 distinct commits**, all present in the local Git inventory. We separately fetched all **152** job records for those attempts. No logs, code, model responses or credentials are needed in the export.

| Check | Supported | Contradicted | Withheld |
| --- | ---: | ---: | ---: |
| “This workflow attempt passed” — 76 runs | 69 | 7 | 0 |
| “Both the push and pull request runs passed” — 46 commits | 29 | 1 | 16 |
| Same pair, deliberately wrong expected SHA — 30 controls | 0 | 0 | 30 |

All 16 incomplete groups contained only a push run. Five of those pushes failed. The **pair policy requires complete coverage before classifying**. The trace retains the matched push and its result, but the receipt says `unavailable` for the pair. Inspect a named attempt to verify that narrower claim. A missing PR run does not imply that one was required by the branch policy.

We saw a practical failure mode: of the seven failed workflow runs, three failed only `images`, one failed only `product` and three failed both. Looking at just one successful job could therefore mislead a reviewer. The two named job outcomes matched the workflow conclusion on 76/76 attempts. These are two views of **one provider**, not independent signers. An independent SQL implementation over the same scoped rows agreed with all 76 attempt and 46 pair classifications. Studio's server-side reviewer reopened the saved traces and recomputed 152 receipts (76 + 46 + 30). That receipt count is distinct from the 152 underlying GitHub jobs.

This is **retrospective integration coverage**, not an agent accuracy study. The assertions were fixed for the exercise, not statements collected from 76 agents. Historical runs are correlated, the controls reuse them, and the listing identifies the historical runs to examine. Git reachability is a cross-check, not a pre-registered selection. We did not measure time saved or validate deployments. Do not market these counts as an error rate, a comparison win over SQL, or a customer result.

## Use on an internal change

From a trusted, reviewed checkout of this repository, with the [private service](self-host.md) running and the host GitHub CLI authorized for Actions reads:

```sh
git rev-parse HEAD
make review-pr                    # test the explicit assertion “both passed”
make review-pr PROPOSAL=failed    # only if that was the actual assertion
make review-pr PROPOSAL=unknown   # preserve an abstention
```

Choose the label **before** seeing the result. Use a fixed reviewed checkout; never execute a pull request's Makefile with reviewer credentials. Do not interpolate free-form agent text into shell commands. For untrusted work, keep collection on a separate protected reviewer and supply an independently approved full SHA to the installed checker. `make review-pr` is for internal use, not an installed GitHub check or background job.

The target resolves the local HEAD once, asks GitHub for workflow `471240882` filtered by that SHA, and passes only selected fields over stdin to the private container. No run IDs are needed. GitHub supplies the current attempt for each listed run. This differs from [nominating one exact attempt](self-host.md#use-our-own-pr-as-the-first-internal-integration). Both checks are point-in-time observations. A checkout may be dirty and a branch may have advanced: neither is a statement about your working tree, a merge commit, all required checks or a deployment.

1. `src/studio/ci_review.py` validates every row before checking the listing count, distinct run IDs and exactly one `push` and one `pull_request` for the selected repository, workflow and SHA. Malformed input or a fetch failure is an error. A missing, duplicate, unexpected, truncated or mismatched listing yields `binding: unavailable` with no record or fields. Studio shows the recorded coverage reason from the observation trace for diagnosis, not as an independently verified fact.
2. A matched pair with a pending, cancelled or otherwise unresolved run has `binding: eligible` but `reason: missing_field`. Only a fully resolved pair can answer whether `{push, pull_request}` is a subset of the successful events. `PROPOSAL=failed` means at least one failure in that pair. The receipt pins the snapshot; re-running creates a separate recording.
3. In **DevTools → Refresh**, select `CI pair/<SHA prefix>/<coverage>`. Confirm the full SHA, inspect **GitHub Actions observation** and read the recomputed finding. `complete` describes coverage, **not** success. `ok` means recording completed. A missing or invalid review is never a pass. The service trusts local operator files, not a GitHub signature. The UI does not make a live GitHub request.
4. Keep normal GitHub review and merge controls. The checker exits 0 for support (including a correctly proposed **failure**), 1 for contradiction, 3 for withheld/abstention, and 2 for invalid inputs. Make reports command failures as a nonzero Make status; use the JSON for findings. No exit code authorizes a merge.

## Repeat the retrospective

Use a full, reviewed Git clone, `make setup`, and a host `gh` login. Run outside the private service. The collector makes one read for the workflow listing and one per attempt for job metadata; it refuses a history that exceeds one page rather than silently sampling. This is an intentionally bounded historical audit, not ongoing monitoring. Do not upload the resulting directory or include it in a kit.

```sh
umask 077
work=$(mktemp -d)
.venv/bin/python -B -m lab.verification.ci_collect "$work/evidence"
.venv/bin/python -B -m lab.verification.ci_history "$work/evidence" > "$work/report.json"
```

`ci_history` is offline. It validates the repository, workflow, Git revision inventory, attempt identities, the two expected job names and job counts. It checks the receipt binding, reason, reference and verdict as well as the pair coverage. All 30 wrong-SHA controls had to report `identity_mismatch` and `unavailable`, not just an unknown verdict. It rejects duplicate runs, wrong job identities, missing files, receipt drift, differences from SQL and any decisive workflow with an unresolved job. When both workflow and jobs are unresolved, the run counts toward `job_check.unresolved`, which must be zero to report complete job agreement. New runs change the snapshot and counts. The original minimized listing's SHA-256 was `06faf3070c9a8eac7c5f96e39264bb27d72248a49b1fd3a2cdcc6b0103d3cc99`.

## Next decision

Have three developers try the fictional example without coaching. For an approved shadow trial, retain the original typed agent assertion and chosen revision before collection. Compare investigation time and correctness against the existing GitHub/SQL workflow on consecutive cases. Keep unknowns and setup failures. The [pilot gate](self-host.md#before-making-it-mandatory) requires no unsupported clearances and no accuracy loss. The retrospective does **not** satisfy it.
