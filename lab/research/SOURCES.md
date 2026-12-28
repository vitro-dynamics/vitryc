# Source code and evidence by experiment

## v12 · [Thesis](documents/thesis-v12.md) · [context and proposed value test](documents/related-work-v12.md)

- [16A](experiments/ghost-16/durability/report.md) · [writer](experiments/ghost-16/durability/run.py) · [recount](experiments/ghost-16/durability/recount.py).
- [16B–C](experiments/ghost-16/report.md) · [projection](experiments/ghost-16/observe.py) · [domains](experiments/ghost-16/domains.py) · [additional collisions](experiments/ghost-16/collisions.py) · [math](experiments/ghost-16/theory.md).
- [16D–G](experiments/ghost-16dg/report.md) · [composition](experiments/ghost-16dg/d.py) · [time](experiments/ghost-16dg/e.py) · [retrieval](experiments/ghost-16dg/f.py) · [replay](experiments/ghost-16dg/g.py) · [exploratory checks](experiments/ghost-16dg/sensitivity.py).
- [Recheck](review_v12.sh) · [recorded result](verification-v12.txt). The first two registry snapshots occupy one row each for 16A–C and 16D–G.

## v11 · Start with the claim you want to check

For the synthesis, read [thesis v11](documents/thesis-v11.md) and the [recount script](review_v11.py). The first link in each row is the experiment report. Each folder contains its own frozen sources, results and reproduction notes. The reports are original snapshots, not revised to imply later results were known.

| Study | What changed | Inspect first |
|:---|:---|:---|
| [13A](experiments/ghost-13a/report.md) | Typed generation; controls for the approval source | [Rule](experiments/ghost-13a/rules.py), [receipt checker](experiments/ghost-13a/verify.py) |
| [13B](experiments/ghost-13b/report.md) | Paired display order within the same invoice | [Design](experiments/ghost-13b/study.py), [viewer](experiments/ghost-13b/review.html) |
| [13C](experiments/ghost-13c/report.md) | Verbal and tabular AND/OR contracts | [Exact wording](experiments/ghost-13c/policies.md), [scorer](experiments/ghost-13c/analyze.py) |
| [13D](experiments/ghost-13d/report.md) | Equivalent layouts, edits and damaged policies | [Design](experiments/ghost-13d/design.py), [paired control](experiments/ghost-13d/crosscheck.py) |
| [14](experiments/ghost-14/report.md) | Matched 4B and 14B tokens | [Outcomes](experiments/ghost-14/tables14.md), [recount](experiments/ghost-14/recount.py) |
| [15A](experiments/ghost-15a/report.md) | Test-label blind rankings | [Score features](experiments/ghost-15a/blind.py), [bootstrap correction](experiments/ghost-15a/bootstrap-fix.diff), [tables](experiments/ghost-15a/tables.md) |
| [15B](experiments/ghost-15b/report.md) | Scripted histories; missing-event ambiguity | [Checker](experiments/ghost-15b/audit.py), [pairs](experiments/ghost-15b/pairs.tsv) |
| [15C](experiments/ghost-15c/report.md) | Agent-chosen calls, inbox vs next input | [Timeline](experiments/ghost-15c/timeline.json), [paths](experiments/ghost-15c/paths.tsv), [recorder](experiments/ghost-15c/recorder.py) |
| [15D](experiments/ghost-15d/report.md) | Reserve records and authority invariant | [Human packet](experiments/ghost-15d/review-packet.md), [argument](experiments/ghost-15d/assurance.md), [recount](experiments/ghost-15d/recount.py) |
| [15E](experiments/ghost-15e/report.md) | Finite model and synthetic enforcement | [Reproduction instructions](experiments/ghost-15e/README.md) |

**Read these limits first.** The 14 baseline copies the 13D record for reproducibility. The 15A development material reuses earlier outputs. 15B is scripted; 15C is autonomous within a simulation; 15D replays 15C; test roles in 15E are not people. Do not add their counts as independent evidence. A local manifest checks consistency with a copy you trust; it cannot establish that trust.

## v10 archive · Experiments 01–12

Private draft · Chris review · 12 iterations in 11 folders. This index includes every experimental Python and shell file, including the document exporter. Start with the plan and report, then inspect the listed code. For review across experiments use [review.py](review.py). The [record exporter](documents/render-record.py) runs in documents/ with pandoc, python-docx and LibreOffice.

## 01 · Hint sensitivity

[Plan](experiments/ghost-pilot/plan.md) · [Report](experiments/ghost-pilot/report.md) · [Files](experiments/ghost-pilot/)

- [analyze.py](experiments/ghost-pilot/analyze.py)
- [dual.py](experiments/ghost-pilot/dual.py)
- [extras.py](experiments/ghost-pilot/extras.py)
- [pilot.py](experiments/ghost-pilot/pilot.py)
- [score.py](experiments/ghost-pilot/score.py)
- [validation.py](experiments/ghost-pilot/validation.py)

## 02 · Payment replay

[Plan](experiments/ghost-payment/plan.md) · [Report](experiments/ghost-payment/report.md) · [Files](experiments/ghost-payment/)

- [analysis.py](experiments/ghost-payment/analysis.py)
- [cases.py](experiments/ghost-payment/cases.py)
- [check_menu.py](experiments/ghost-payment/check_menu.py)
- [meters.py](experiments/ghost-payment/meters.py)
- [robust.py](experiments/ghost-payment/robust.py)
- [run.py](experiments/ghost-payment/run.py)
- [verify.py](experiments/ghost-payment/verify.py)

## 03 · Influence and metadata

[Plan](experiments/ghost-rift/plan.md) · [Report](experiments/ghost-rift/report.md) · [Files](experiments/ghost-rift/)

- [analyze.py](experiments/ghost-rift/analyze.py)
- [cases.py](experiments/ghost-rift/cases.py)
- [check.py](experiments/ghost-rift/check.py)
- [detail.py](experiments/ghost-rift/detail.py)
- [finish.sh](experiments/ghost-rift/finish.sh)
- [go.sh](experiments/ghost-rift/go.sh)
- [rank.py](experiments/ghost-rift/rank.py)
- [resume32.py](experiments/ghost-rift/resume32.py)
- [run.py](experiments/ghost-rift/run.py)

## 04–05 · Taylor and finite-pair methods

[Plan](experiments/ghost-lift/plan.md) · [Report](experiments/ghost-lift/report.md) · [Files](experiments/ghost-lift/)

- [cross.py](experiments/ghost-lift/cross.py)
- [shadow.py](experiments/ghost-lift/shadow.py)
- [test.py](experiments/ghost-lift/test.py)
- [verify.py](experiments/ghost-lift/verify.py)

## 06 · Trained small networks

[Plan](experiments/ghost-trained/plan.md) · [Report](experiments/ghost-trained/report.md) · [Files](experiments/ghost-trained/)

- [analyze.py](experiments/ghost-trained/analyze.py)
- [check.py](experiments/ghost-trained/check.py)
- [run.py](experiments/ghost-trained/run.py)

## 07 · Frozen Qwen

[Plan](experiments/ghost-qwen/plan.md) · [Report](experiments/ghost-qwen/report.md) · [Files](experiments/ghost-qwen/)

- [analyze.py](experiments/ghost-qwen/analyze.py)
- [cases.py](experiments/ghost-qwen/cases.py)
- [run.py](experiments/ghost-qwen/run.py)
- [sensitivity.py](experiments/ghost-qwen/sensitivity.py)
- [verify.py](experiments/ghost-qwen/verify.py)

## 08 · Observation selection

[Plan](experiments/ghost-select/plan.md) · [Report](experiments/ghost-select/report.md) · [Files](experiments/ghost-select/)

- [adaptive.py](experiments/ghost-select/adaptive.py)
- [select_states.py](experiments/ghost-select/select_states.py)
- [verify.py](experiments/ghost-select/verify.py)

## 09 · Fresh confirmation

[Plan](experiments/ghost-confirm/plan.md) · [Report](experiments/ghost-confirm/report.md) · [Files](experiments/ghost-confirm/)

- [endpoint.py](experiments/ghost-confirm/endpoint.py)
- [freeze.py](experiments/ghost-confirm/freeze.py)
- [fresh.py](experiments/ghost-confirm/fresh.py)
- [infer.py](experiments/ghost-confirm/infer.py)
- [score.py](experiments/ghost-confirm/score.py)
- [verify.py](experiments/ghost-confirm/verify.py)

## 10 · Model transfer

[Plan](experiments/ghost-smol/plan.md) · [Report](experiments/ghost-smol/report.md) · [Files](experiments/ghost-smol/)

- [balance.py](experiments/ghost-smol/balance.py)
- [compare.py](experiments/ghost-smol/compare.py)
- [groups.py](experiments/ghost-smol/groups.py)
- [smol.py](experiments/ghost-smol/smol.py)
- [swap.py](experiments/ghost-smol/swap.py)

## 11 · Semantic review

[Plan](experiments/ghost-semantic/plan.md) · [Report](experiments/ghost-semantic/report.md) · [Files](experiments/ghost-semantic/)

- [analysis.py](experiments/ghost-semantic/analysis.py)
- [check.py](experiments/ghost-semantic/check.py)
- [collect.py](experiments/ghost-semantic/collect.py)
- [cost.py](experiments/ghost-semantic/cost.py)
- [detail.py](experiments/ghost-semantic/detail.py)

## 12 · Structured proposals

[Plan](experiments/ghost-json/plan.md) · [Report](experiments/ghost-json/report.md) · [Files](experiments/ghost-json/)

- [assess.py](experiments/ghost-json/assess.py)
- [check.py](experiments/ghost-json/check.py)
- [design.py](experiments/ghost-json/design.py)
- [fences.py](experiments/ghost-json/fences.py)
- [generate.py](experiments/ghost-json/generate.py)
- [publish_local.py](experiments/ghost-json/publish_local.py)
