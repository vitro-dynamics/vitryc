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
| Timed test only | 30 to 58 violations: too few to show a miss rate under 5% |
| Go | 59 or more of each. Use the largest size that fits |

Stop here too if a setting in the merchant's current tools, or a query that totals refunds by order, already settles the queue.

### Stage 1: past cases, scored by computer

Fix the sample before running any tool. Draw at random within three groups:

| Group | Take | Why |
|---|---|---|
| Violations someone already confirmed | 93 | Violations are rare, so take more than their share |
| Clean refunds someone already confirmed | 93 | False alarms need their own count |
| Refunds nobody ever checked | 60 | Known violations are the ones people caught. This group shows what they missed |

Record how many refunds each group really holds. The scorer uses those counts to weight results back to normal volume, so the extra violations don't distort the totals.

Two people label the unchecked group without seeing any tool's answer. Then `recheck` lists every case where a tool and a label disagree, mixed with at least as many where they agree. Someone relabels them all without knowing which is which. Rechecking only the disputes would let label changes help the tools and never hurt them.

**To pass:** at most 1 violation cleared and at most 1 false alarm, and no more than 10% of settled violations or clean cases left as "unknown". Passing only earns Stage 2. It isn't a reason to buy, because SQL will probably pass too.

### Stage 2: fresh cases, timed

- **60 fresh cases** that closed after the rule was frozen, taken in order with none skipped.
- **30 more with the processor result hidden**, where "unknown" is right by design. Reviewers are told some cases lack records. These are scored separately and never count as normal volume. Cut these first if time is short.
- **Three reviewers.** Each case is reviewed three times, once per method, by three different people. In each set of three cases every reviewer uses each method once, so a slow reviewer can't favor a method.
- **A defensible answer** matches the settled label, cites a record that supports it and comes within 30 minutes. Someone who can't see the method checks the citation. Any other answer counts as the full 30 minutes, so a fast wrong answer never helps.

**To pass:** against *each* rival, Vitryc's average time is at least 25% lower and the 95% limit rules out no saving. Its reviewers must also clear no more violations than with either rival. No other route to a pass exists.

## What each size can show

"Could be" is the worst true rate still consistent with the result, at 95% confidence, one-sided.

| Size | Violations and clean cases, each | Never checked | Timed cases (plus hidden-record) | Can show | Can't show |
|---|---:|---:|---:|---|---|
| Small | 30 | 30 | 30 (+15) | No misses: could be 9.5%. A time saving near 50% | A miss rate under 5%. It would miss a true 35% saving one time in three |
| Minimum | 59, no misses allowed | 60 | 45 (+21) | A miss rate under 5% | Much about a good tool: one that truly misses 1% fails 45% of the time |
| **Recommended** | **93, one miss allowed** | **60** | **60 (+30)** | A miss rate under 5%, and a true 40% saving 9 times in 10 | Hidden violations below about 5% of unchecked refunds |
| Strong | 181, four misses allowed | 300 | 90 (+45) | The same, with a 96% pass chance for a tool that misses 1%. Hidden violations down to 1% | That results carry over to another merchant |

The count that matters is violations, not cases. No misses in 8 violations could still mean 31%.

**Why 93.** Both 59 with no misses and 93 with one miss show "under 5%", and a tool that truly misses 5% passes either about 1 time in 20. But a tool that misses 1% passes 76% of the time at 93, against 55% at 59. Wrong labels matter as much: with 1% wrong labels, a *perfect* tool passes only 76% of the time without the recheck.

**Why 60 timed cases.** Chance of each result against one rival, from [simulation](../lab/pilot/design.py):

| True time saved | Passes | Stops at halfway | Finishes and rules out a 25% saving |
|---:|---:|---:|---:|
| 0% | under 1% | 50% | 30% |
| 25% | 41% | 6% | 5% |
| 35% | 81% | 1% | 1% |
| 40% | 92% | under 1% | under 1% |
| 50% | about 100% | under 1% | under 1% |

A true saving of exactly 25% passes less than half the time, because 25% is the bar. Vitryc has to beat both rivals, so its real chance is somewhat lower than shown. The simulation assumes review times vary by a typical amount (0.6 on a log scale). That is a guess until Stage 0 or practice cases measure it; at 0.8, the 40% row falls to 85%.

**Why not the old rule.** The 30-case kit passed Vitryc for a 25% faster median *or* one more correct case than SQL. With no real advantage, that passes about 38% of the time, mostly through the "or".

**Comparing accuracy with SQL needs disagreements.** Cases where both agree say nothing about which is better. At least five disagreements, all in Vitryc's favor, are needed before chance is an unlikely explanation. Past invented tests had none in 60 cases, so expect no accuracy winner.

Run `python -m lab.pilot sizes` for every table.

## Rules fixed in advance

**Unsettled cases.** If the two labels differ, a third person decides. If they can't, the case stays in the report. It counts against a method whose answer either labeler contradicted. Over 10% unsettled means no verdict. In the timed stage nobody can defend an unsettled case, so all three methods get the full time.

**Stopping early.** Stop Stage 1 at the second missed violation or second false alarm. In Stage 2, look once, after half the blocks: stop if Vitryc is no faster than either rival so far. Never stop early because it's winning. Stopping only for bad news can't raise the chance of a false pass. Stop at once for a privacy problem, missing permission or records that turn out to be incomplete.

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
| `stop` | Vitryc made too many errors on these records | Find out whether the records or the rule failed. Don't retest the same cases |
| `not_enough_evidence` | No claim either way | Not a win. Rerun only if a buyer asks |

Also drop refunds if three merchants in a row stop at Stage 0. (Three is a judgment, not a statistic.)

**If accuracy ties,** which is likely, a buyer could still pay for three things: less reviewer time, if Stage 2 shows it; a case a second person can reopen later to see what was known on the day; and someone else keeping the rule and exports working. The SQL sheet already does much of the second. Without a time saving, that leaves upkeep, which is a weak reason to buy.

## What it costs the merchant

Eight minutes a review is an assumption. Stage 0 measures the real figure.

| Work | Recommended size |
|---|---:|
| Stage 0 export and sign-off | about 1 day |
| Stage 1 labels: 60 cases × 2 people, plus about 20 rechecks | about 19 hours |
| Stage 2 labels: 60 cases × 2 people | about 16 hours |
| Stage 2 timed reviews: 90 cases × 3 people | about 36 hours, 12 each |
| Checking citations: 270 answers at 2 minutes | about 9 hours |

## Running it

Use a folder outside Git that only you can read. Real records need a written permission reference with an expiry date in `manifest.json`; the kit refuses them otherwise.

```sh
python -m lab.pilot demo ~/pilot-demo                 # everything, on invented data

python -m lab.pilot census census.csv                 # Stage 0
python -m lab.pilot check EXPORT
python -m lab.pilot recheck EXPORT --seed 41          # Stage 1: who to relabel, blind
python -m lab.pilot score EXPORT

python -m lab.pilot withhold EXPORT --count 30 --seed 42 --out TIMED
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

Or import single files on Studio's Import page. Studio rebuilds each finding with its own copy of the rule, and `send` stops if any case differs from the export.

<details>
<summary>File formats</summary>

Amounts are whole cents. Times are Unix seconds. Leave unknown values blank.

| File | Columns |
|---|---|
| `census.csv` | `refund_ref`, then yes/no for `amount`, `result`, `approval`, `history` (old values kept with times), `complete` (someone vouches for the full order history), then `outcome` (`violation`, `clear`, `unknown` or blank), `confirmed_by` (`finance`, `audit`, `processor`, `outside`, `support` or blank), `review_minutes` |
| `manifest.json` | `schema` (`vitryc-pilot-v2`), `evidence` (`synthetic` or `authorized_export`), `stage` (`past` or `fresh`), `nonce`, `policy`, `strata` (each group's real refund count), `registered_cases`, optional `plan`, and `authorization` for real records |
| `refunds.csv` | `order_id,refund_id,amount_cents,currency,issued_at,outcome,approval,seen_at`. One row per version, for every refund on each sampled order |
| `coverage.csv` | `order_id,complete_through,seen_at` |
| `cases.csv` | `case_id,order_id,refund_id,known_at,stratum`. One case per order |
| `adjudications.csv` | `case_id,role,label`. Roles: `verified`, `reviewer_a`, `reviewer_b`, `resolver`, `recheck` |

The demo folder has a filled-in example of each except the census.

</details>

## Limits

- Three reviewers at one merchant show what happened for them. They don't show that other people would save time.
- No tool here can spot a wrong source record. If the export omits store credit, every method misses the same violation.
- Stage 1's figures describe the records and the rule as much as the tool.
- Before any customer data moves, also run a usability session on invented cases: can someone new explain why a finding changed, without coaching?
