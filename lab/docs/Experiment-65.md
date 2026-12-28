# Experiment 65 · Did the planner cut evidence reads?

**No panel reached the predeclared 10% improvement over the strong fixed-order baseline.** On public data the small advantage was a lookup-order effect. Always reading every source was much less efficient, but it was not the most credible comparator.

[Plan frozen before collection](Experiment-65-plan.md) (commit a028001) · [public metadata](../vitryc/studies/actions65.json) · [per-case decisions and read sequences](../reports/actions-65.json) · [code](../vitryc/studies/measure.py).

| Panel | Scored | All permitted reads | Fixed with stopping | Vitryc | Planner vs fixed | Planner wins / ties / losses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| External CI replay | 60 | 180 | 158 | 153 | 3.165% fewer | 6 / 53 / 1 |
| Exhaustive routed policy | 32 | 160 | 80 | 80 | tied | 4 / 24 / 4 |
| Routing observation withheld | 32 | 128 | 96 | 96 | tied | 8 / 16 / 8 |

All methods matched the independent policy labels, with zero false clears. The panels had 1, 0 and 20 unresolved cases respectively for every method. All 432 scored method-case executions completed (240 external and 96 per constructed panel); no retry or omitted case. The withheld panel includes both values of the hidden field for every visible history; it is 16 unique visible states, not 32 independent samples. No timing or monetary benefit was measured.

## External replay

On December 26, 2026 we fetched one public page each for psf/requests [Tests](https://api.github.com/repos/psf/requests/actions/workflows/3526169), Lint and Type via the Actions API. IDs: 3526169, 27729629, 247665300 respectively. The response counts were 90, 90 and 83 completed pull_request runs. We retained only run ID, head SHA, attempt and conclusion plus source and capture metadata. SHA-256 of the frozen JSON: `1edd25e0dc3896dbf6e3fed60bbe9457fc9860dd9025e47172942dfa65218739`. Reference rule: any reported failure is a violation; three successes clear; otherwise unknown. We joined by head, not PR number. Each source can be missing or cancelled. This is our hypothetical policy, not that project's merge rule or an assessment of its developers.

The oldest 30 Tests heads trained the fixed comparator. Tests → Lint → Type won the training tie (86 reads); it is also the ordinary baseline. The newer 60 returned 45 clear, 14 violations and 1 unknown. Vitryc used 2.55 reads per head vs 2.633 for that fixed order and 3 for collecting everything. It stopped after 27 fewer reads than the latter (15%), but saved only five relative to early stopping. These are **logical** lookups on an already collected snapshot, not HTTP requests avoided. It took three paginated list requests to capture the source material.

Post hoc sensitivity check: all six static orderings on the 60 scored heads cost 153–166 reads. Lint → Tests → Type also used 153, exactly tying Vitryc. For this conjunction with equal weights the planner's tie-break effectively selects that order. This does not demonstrate a unique advantage from adaptivity. Do not tune on these heads and claim them as a new test.

## Reproduce

```sh
docker compose run --rm -T lab measure
docker compose run --rm -T lab experiment65 > scratch-65.json
docker compose run --rm -T lab reports --check
```

The frozen replay is offline. To repeat the capture for exploration, use `python3 tools/capture_actions65.py fresh.json`, then `vitryc measure --cohort fresh.json`. Overlapping heads are not independent replication. For the next independent trial, preselect an unseen repository and window, use the team's actual CI order and logged source costs, and keep the same accuracy guardrails. [Experiment 64](Reviewer-pilot.md) measures paired human time separately.
