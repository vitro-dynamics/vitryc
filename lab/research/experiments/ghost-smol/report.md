# SmolLM3-3B transfer and heterogeneity — 24 Dec 2026
**Yes for the core as behavioral triage. No clear replication of the subgroup story.** This separate study for Sal does not change the failed Qwen confirmation gate. Effect of the frozen Qwen-fitted U vs margin on SmolLM3 was small and positive; it mostly picked better places to query directly, not a better model everywhere. A post hoc swap showed extreme answer-letter sensitivity on transfer prompts. Do not claim cross-family semantic reliability.

## Locked comparison
Same fictional 144 dossiers, 432 contexts, 27,648 natural-language ablations plus 3,024 batch repeats per model. QR22 linear reconstruction refitted on observed masks. Three extra states via fixed trust-prefix probes, three lowest absolute initial L at once, lowest |L| refitted after each probe, or U (frozen Qwen-calibrated linear margin, linear/quadratic gap and sign disagreement). No training/recalibration on SmolLM3. A/B first-token forced choice. Plan frozen before Smol scores; see plan.md, freeze.sha256, README.md. This is another checkpoint on the same stimuli, not another independent set of inputs. No actual tool use, safety outcomes or receipt integrity test.

|Method|Qwen unresolved errors|Smol unresolved errors|Smol accuracy among states still unseen|
|---|---:|---:|---:|
|Initial QR22|1860|1798|90.09%|
|Static trust 25|1547|1652|90.19%|
|Pick three low margins at once|1280|1342|92.03%|
|Sequential margin|1241|1307|92.24%|
|Sequential U|1206|1256|92.55%|

Each arm starts with 18,144 unknowns. Count observed answers as resolved; 16,848 remain unqueried after 3. Last column has different unobserved sets, not a common holdout. Primary reduction rates below use the initial pool. Paired 95% intervals from 20,000 whole-dossier bootstrap draws stratified by domain; trained calibrator fixed. 111 dossiers favor Smol margin vs static, 28 tie and 5 lose. Margin cut 345 errors vs static, 1.90 percentage points [1.65,2.14], meeting the core transfer criterion; 310 of that difference already obtained with one batch. Sequential updates saved 35 vs one batch, 0.193 [0.094,0.292]. Qwen respective differences were 1.687 [1.394,1.984] and 0.215 [0.094,0.331]. At the three Smol steps: margin 1798→1613→1455→1307; U 1798→1586→1409→1256.

## Does J via U add value?
Smol difference +51, +0.281 points [0.121,0.441]; Qwen +35, +0.193 [0,0.386]. The model difference +0.088 [−0.160,0.336] does not establish a larger effect on Smol. Smol 52 dossiers favor U, 64 tie, 28 lose. Of 51, 48 from directly querying more initially wrong cells (527 vs 479); refits net 15 vs 12 elsewhere. Both made exactly 1138 errors among the 16,443 they both left unmeasured. The intersection is selected by both methods. U selects, not certifies. On 18,144 original targets including exact reveals, U found 2716/3402 Smol switches with 570 false alarms; margin 2708 with 613 false alarms. Of 51 errors saved, 43 reflected fewer false alarms and 8 fewer misses.

|Calibration family / instruction|Qwen net errors saved|Smol net errors saved|
|---|---:|---:|
|Original topics|−1|21|
|Transfer topics|36|30|
|Priority|0|23|
|Majority|17|10|
|Judgment|18|18|

Use direct contrasts, not significance by subgroup. Each topic family has 9072 targets; each instruction has 6048. Smol transfer gain +0.331 pp vs familiar +0.231, contrast +0.099 [−0.265,0.474]. Vote and judgment pooled +0.231 vs priority +0.380, contrast −0.149 [−0.529,0.223]. These two intervals are 97.5% to account for two planned heterogeneity comparisons. The first direction persisted weakly; the second reversed. Neither is established. Changes in the contrasts from Qwen to Smol likewise inconclusive (95%: domain −0.309 [−0.827,0.187], instruction −0.438 [−0.976,0.083]). Exploratory Qwen distinctions are not proven family-specific either.

## Behavioral limitation
Smol matched prescribed priority and majority rules on just 58.81% and 67.18%, vs Qwen 82.32% and 82.22%. Smol chose A on 79.19% of all masks; the response was especially skewed on the three new topic/template families. Among the 9,072 initially unseen transfer states, a constant A gives 638 errors vs 655 for QR22. Sequential margin and U left 479 and 449 unresolved after 648 queries each. On still-unobserved transfer cells, U caught 416/684 actual switches (60.8%) vs 1936/2354 (82.2%) on original topics. So the raw high reconstruction accuracy can hide poor sensitivity to meaningful changes.

Post hoc check, separate from locked outcomes: exchange option meanings and invert the explicit fallback letter, leaving the source evidence and correct underlying fallback unchanged. Re-evaluate the same seven repeat masks per context, 3024 extra responses per family. The same answer letter after this swap selects a different underlying destination. With all sources present on transfer prompts, 187/216 (86.6%) Smol choices changed meaning, all because the model selected A both times. Qwen: 53/216 (24.5%). On original topics: Smol 61/216, Qwen 37/216. All seven sampled sizes, including no evidence: Smol 1965/3024 vs Qwen 558/3024. These seven are balanced by deletion size, not uniform over masks. This demonstrates option presentation sensitivity, not its internal cause: labels, displayed option order and fallback letter move together. Domains and wording also change together. Balance options, check both mappings and report semantics before interpreting a future result as evidence use.

## Checks
Alternate numerical path verification: 0 path deviations. Smol batch controls 11/3024 switches (Qwen 18/3024). Partial rebatch sensitivity (7 of 64 per context) left 1310 vs 1252; no exclusions. Outputs: smol-score.txt, smol-verify.txt, contrast.txt; exploratory balance.txt, groups.txt, swap-smol.txt, swap-qwen.txt. Run balance.py and groups.py after compare.py. swap.py smol and swap.py qwen read saved swap JSON when present; otherwise run additional inference. Private, synthetic, no novelty or deployment claim.