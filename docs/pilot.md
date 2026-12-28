# Refund pilot: design and running guide

**No customer has signed up and no real refund records exist here.** Every result this kit has produced comes from invented data. It shows that the tools run and nothing about Vitryc's value.

**The question:** does Vitryc get a reviewer to an answer they can defend faster than today's process *and* faster than a good SQL query with a checklist? Accuracy will probably tie, because all three read the same records. So this pilot tests time, and whether people correctly say "unknown" when a record is missing.

The one-page version for a buyer is [pilot-buyer.html](pilot-buyer.html). The kit is in [`lab/pilot`](../lab/pilot). It reads exported files on one computer and connects to no live system. The pilot doesn't use fork or replay.

## The three rivals

| Rival | What it is |
|---|---|
| Today's process | The merchant's own people with the tools and records they use now |
| SQL and checklist | [One query and a one-page case sheet](../lab/pilot/rival.py) with a [checklist](../lab/pilot/rival-checklist.md). An independent author wrote it to beat Vitryc, without seeing Vitryc's code |
| Vitryc | The same cases opened in Studio |

SQL is a strong rival. Its sheet puts the limits, the running total, the deciding records and the missing record on one screen. Studio currently says "Failed: refund" and leaves the reader to find the sum. **Fix that before paying for a timed test, or expect SQL to win.**

## Stages

### Stage 0: one day, records the merchant already has

One row per closed refund from the last 90 days, with yes/no columns and no customer details. `census` counts the refunds whose outcome someone independent confirmed (finance, audit, the processor or an outside party). The team that issued the refund doesn't count.

| Result | Rule |
|---|---|
| Stop | Under 30 usable violations or under 30 usable clean refunds |
| Fix records first | Under 80% of confirmed refunds have every record |
| Timed test only | 30 to 58 of either: too few to show a miss rate under 5% |
| Go | 59 or more of each. Use the largest size that fits |

Stop here too if a setting in the merchant's current tools, or a query that totals refunds by order, already settles the queue.

### Stage 1: past cases, scored by computer

Fix the sample before running any tool. First pick one refund per order: a confirmed violation if the order has one, otherwise its last refund. Then draw at random within three groups:

| Group | Take | Why |
|---|---|---|
| Violations someone already confirmed | 93 | Violations are rare, so take more than their share |
| Clean refunds someone already confirmed | 93 | False alarms need their own count |
| Refunds nobody ever checked | 60 | Confirmed violations are the ones people caught. This group looks for the rest |

Draw three spare confirmed cases of each kind, in case a recheck changes a label. Record how many orders each group really holds. The scorer weights results back to normal volume with those counts, so the extra violations don't distort the totals.

**The error limits cover confirmed violations and confirmed clean refunds only.** Hidden violations may be harder to spot, and 60 unchecked refunds will contain very few. The report counts that group separately. Even with no errors anywhere, the weighted result can only say "fewer than about 63 missed per 1,000 refunds".

Two people label the unchecked group without seeing any tool's answer. Then `recheck` lists every case where a tool and a label disagree, mixed with at least ten where they agree. Someone relabels them without knowing which is which. If that changes a label nobody disputed, a third person decides (role `final`). If the change stands, recheck every label, which takes about 33 more hours. This check reduces bias but can't remove it: if three labels share the tools' mistake, ten extra checks usually miss all three.

**To pass:** no more than 1 violation cleared, 1 false alarm and 1 answer given without enough evidence, and at most 10% of confirmed violations or clean cases left as "unknown". Passing only earns Stage 2. It isn't a reason to buy, because SQL will probably pass too.

### Stage 2: fresh cases, timed

- **60 fresh cases** that closed after the rule was frozen, taken in order with none skipped.
- **30 more with the processor result hidden**, where "unknown" is right by design. Take these from the next 40 cases, so the 60 stay as they came. Reviewers are told some cases lack records. They are scored separately and never count as normal volume.
- **Three reviewers.** Each case is reviewed three times, once per method, by three different people. In each set of three cases every reviewer uses each method once, so a slow reviewer can't favor a method.
- **Practice first.** Each reviewer does at least two untimed cases with each method, and more until their times settle. Learning halfway through would otherwise look like a slow tool.
- **A defensible answer** matches the settled label, cites a record that supports it and comes within 30 minutes. Someone who can't see the method checks the citation. Any other answer counts as the full 30 minutes.

**To pass**, all of these must hold against *each* rival:

1. The typical (geometric average) time is at least 25% lower, and the 95% limit rules out no saving.
2. Total staff time is at least 15% lower. Many quick answers can't hide a few costly failures.
3. At most 3 fewer defensible answers in the 60 fresh cases, and at most 3 fewer in the 30 hidden-record cases.
4. No more violations cleared.

No other route to a pass exists. The report also says how many fresh cases were violations, because "none cleared" means little if there were none.

## What each size can show

"Could be" is the worst true rate still consistent with the result, at 95% confidence, one-sided. The timing column is the chance of beating both rivals when Vitryc truly saves 40%.

| Size | Confirmed violations and clean, each | Never checked | Timed (plus hidden) | If it passes, true miss rate could be | Beats both at a 40% saving | Can't show |
|---|---:|---:|---:|---:|---:|---|
| `small` | 30, no errors | 30 | 30 (+15) | 9.5% | 60% | A miss rate under 5% |
| `minimum` | 59, no errors | 60 | 45 (+21) | 4.95% | 77% | Much about a good tool: one that truly misses 1% fails 45% of the time |
| **`recommended`** | **93, one error** | **60** | **60 (+30)** | **5.0%** | **84%** | How often hidden violations are missed |
| `strong` | 181, four errors | 300 | 90 (+45) | 5.0% | 92% | That results carry over to another merchant |

The count that matters is violations, not cases. No misses in 8 violations could still mean 31%.

**Why 93.** Both 59 with no misses and 93 with one miss show "under 5%", and a tool that truly misses 5% passes either about 1 time in 20. But a tool that misses 1% passes 76% of the time at 93, against 55% at 59. If it also raises false alarms 1% of the time, it passes both limits 58% of the time at 93 and 31% at 59. Wrong labels do the same harm, which is why the recheck exists.

**Why 60 timed cases.** From [simulation](../lab/pilot/design.py) against both rivals:

| True time saved | Passes | Stops at halfway | Finishes and rules out a 25% saving |
|---:|---:|---:|---:|
| 0% | under 1% | 67% | 26% |
| 25% | 24% | 11% | 7% |
| 35% | 68% | 2% | 1% |
| 40% | 84% | 1% | under 1% |
| 50% | 97% | under 1% | under 1% |

"True time saved" is for reviews that end in a defensible answer. Failures count as 30 minutes, which shrinks the measured saving. A true 25% saving rarely passes, because 25% is the bar.

These figures assume each method fails 5% of the time and review times vary by a typical amount (0.6 on a log scale). **Both are guesses until practice cases measure them.** For a true 40% saving, more variable times (0.8) cut the pass chance to 74%, and doubling Vitryc's failures to 10% cuts it to 49%.

**Why not the old rule.** The 30-case kit passed Vitryc for a 25% faster median *or* one more correct case than SQL. With no real advantage, that alone happens about 35% of the time, mostly through the "or". Its other vetoes would have lowered that by an unknown amount.

**Comparing accuracy with SQL needs disagreements.** Cases where both agree say nothing about which is better. At least five disagreements, all in Vitryc's favor, are needed before chance is an unlikely explanation. Past invented tests had none in 60 cases, so expect no accuracy winner.

Run `python -m lab.pilot sizes` for every table.

## Rules fixed in advance

**Unsettled cases.** If the two labels differ, a third person decides. If they can't, the case stays in the report. It counts against a method whose answer either labeler contradicted, or against any firm answer if nobody labeled it. If more than 10% of the drawn cases are unsettled, there is no verdict. In the timed stage nobody can defend an unsettled case, so all three methods get the full time.

**Stopping early.** Stop Stage 1 when errors pass the limit and the recheck confirms them. In Stage 2, look once, after half the fresh blocks: stop if Vitryc is no faster than either rival so far. Never stop early because it's winning. Stopping only for bad news can't raise the chance of a false pass, but **it doesn't prove there's no saving**. Stop at once for a privacy problem, missing permission or records that turn out to be incomplete.

**Missing records.** Keep the case. "Unknown" is the right answer, and a tool that guesses is wrong.

**The refund policy.** Use the first line that fits, with only what was known at the cutoff.

1. The refund isn't visible yet or has no processor result, or the order's records contradict each other: **unknown**.
2. The processor says it failed: **clear**.
3. Its currency is missing or isn't the policy's, or its amount is missing: **unknown**.
4. It's over the per-refund limit: **violation**, even if approved.
5. It was approved: **clear**.
6. With earlier successful refunds, it's over the order limit: **violation** if approval is "no", **unknown** if approval is blank.
7. The order's history is attested complete, and every other refund up to that time is settled, in the policy currency and not issued at the same moment: **clear**. Failed refunds don't count.
8. Otherwise: **unknown**.

Agree this with the merchant first. A different policy means changing both methods.

## What each result means

| Scorer says | Buyer | Sal |
|---|---|---|
| `discuss_paid_use` | Vitryc beat both rivals for these three reviewers. Discuss paid use | Test a second merchant before claiming it in general |
| `use_sql` | Keep the query. We hand it over | **Drop refunds as a product** |
| `keep_current` | Change nothing | **Drop refunds as a product** |
| `stopped_early` | Change nothing | A true 40% saving would stop here only about 1 time in 100. Don't run another timed test unless Studio's case page has changed. A second early stop means drop refunds |
| `stop` | Vitryc made too many errors on these records | Find out whether the records or the rule failed. Don't retest the same cases |
| `not_enough_evidence` | No claim either way | Not a win. Rerun only if a buyer asks |

`use_sql` and `keep_current` need the full planned test, with a 25% saving over a rival ruled out. Vitryc with a true 25% saving gets one of them about 7% of the time.

Also drop refunds if three merchants in a row stop at Stage 0. (That count, like the second early stop, is a judgment, not a statistic.)

**If accuracy ties,** which is likely, a buyer could still pay for three things: less reviewer time, if Stage 2 shows it; a case a second person can reopen later to see what was known on the day; and someone else keeping the rule and exports working. The SQL sheet already does much of the second. Without a time saving, that leaves upkeep, which is a weak reason to buy.

## What it costs the merchant

Eight minutes a review is an assumption. Stage 0 measures the real figure.

| Work | Recommended size |
|---|---:|
| Stage 0 export and sign-off | about 1 day |
| Stage 1 labels: 60 cases × 2 people, plus about 20 rechecks | about 19 hours (33 more if every label needs a recheck) |
| Stage 2 labels: 60 cases × 2 people | about 16 hours |
| Stage 2 practice and timed reviews: 96 cases × 3 people | about 38 hours, 13 each |
| Checking citations: 270 answers at 2 minutes | about 9 hours |

## Running it

Use a folder outside Git that only you can read. Real records need a written permission reference with an expiry date in `manifest.json`; the kit refuses them otherwise.

```sh
python -m lab.pilot demo ~/pilot-demo                 # everything, on invented data

python -m lab.pilot census census.csv                 # Stage 0
python -m lab.pilot check EXPORT
python -m lab.pilot recheck EXPORT --seed 41          # Stage 1: who to relabel, blind
python -m lab.pilot score EXPORT

python -m lab.pilot withhold FRESH --seed 42 --out TIMED   # Stage 2: FRESH lists 60 cases in order, then 40 spares
python -m lab.pilot plan TIMED --reviewers r1 r2 r3 --seed 42 --out sheet.csv
python -m lab.pilot studio TIMED --out studio         # one Studio file per case
python -m lab.pilot sheets TIMED --out sql            # one SQL sheet per case
python -m lab.pilot collect TIMED sheet.csv --reviewers r1 r2 r3 --seed 42 --out TIMED/reviews.csv
python -m lab.pilot score TIMED
```

Write down each seed before labels exist. To load cases into Studio, start it in a new home folder with `studio/studio-settings.json` as its settings file, then:

```sh
python -m lab.pilot send studio --url http://127.0.0.1:8129   # paste the owner token when it waits
```

Or import single files on Studio's Import page. Studio rebuilds each finding with its own copy of the rule, and `send` stops if any case differs from the export. A Studio project holds 250 cases. Stage 1 is scored without Studio, so the `strong` size doesn't need to fit.

<details>
<summary>File formats</summary>

Amounts are whole cents. Times are Unix seconds. Leave unknown values blank.

| File | Columns |
|---|---|
| `census.csv` | `refund_ref`, then yes/no for `amount`, `result`, `approval`, `history` (old values kept with times), `complete` (someone vouches for the full order history), then `outcome` (`violation`, `clear`, `unknown` or blank), `confirmed_by` (`finance`, `audit`, `processor`, `outside`, `support` or blank), `review_minutes` |
| `manifest.json` | `schema` (`vitryc-pilot-v2`), `evidence` (`synthetic` or `authorized_export`), `stage` (`past` or `fresh`), `size` (`small`, `minimum`, `recommended` or `strong`), `nonce`, `policy`, `strata` (each group's real order count), `registered_cases`, and `authorization` for real records |
| `refunds.csv` | `order_id,refund_id,amount_cents,currency,issued_at,outcome,approval,seen_at`. One row per version, for every refund on each sampled order |
| `coverage.csv` | `order_id,complete_through,seen_at` |
| `cases.csv` | `case_id,order_id,refund_id,known_at,stratum`. One case per order |
| `adjudications.csv` | `case_id,role,label`. Roles: `verified`, `reviewer_a`, `reviewer_b`, `resolver`, `recheck`, `final`. `verified` means someone independent confirmed it before the pilot |

The demo folder has a filled-in example of each except the census.

</details>

## Limits

- Three reviewers at one merchant show what happened for them. They don't show that other people would save time.
- The time limits treat each block of three cases as separate evidence. If one bad day slows a method for many blocks in a row, the limits are too narrow. Spread the work over several days and note each session.
- No tool here can spot a wrong source record. If the export omits store credit, every method misses the same violation.
- Stage 1's figures describe the records and the rule as much as the tool.
- Before any customer data moves, also run a usability session on invented cases: can someone new explain why a finding changed, without coaching?
