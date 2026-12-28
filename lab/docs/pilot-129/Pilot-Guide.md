# Vitryc refund pilot · Operator guide, build 129

For the person running a pilot with one team. Use it with [Pilot-Brief.html](Pilot-Brief.html), which holds the demo script, the fit questions and the cost calculator. Export format, refund policy and report fields: [Shadow 126](../Shadow-126.md).

**Where this stands.** Both the accuracy check and the timed review now work offline from the intake format. The next step is mapping a customer's records with written permission. No customer has run this, nobody has measured a time saving, and SQL tied on the invented cases.

## 1. Permission and data minimization

Do not receive a file until every line is done. This is a working checklist, not legal advice; the customer's own privacy and legal owners decide what else applies.

**Written permission**

- [ ] Signed by someone with authority over the data. Record the reference, not the document, in `manifest.json`.
- [ ] Purpose is `offline_shadow_evaluation` for one store and one refund rule. No live actions, model calls, training or publication.
- [ ] Names every field, everyone who may see case-level data, and where it will be stored.
- [ ] Sets an expiry date (`expires_on`), a deletion date, and who confirms deletion, including backups and downloads.
- [ ] States whether totals may be shared outside the two teams. Small counts can identify a case.
- [ ] Covers the staff being timed. Results describe the method, not individual performance.

**The export**

- [ ] Only the columns in the intake contract. No names, emails, addresses, card data, message text or free-text notes.
- [ ] The customer replaces order, refund, case and reviewer IDs before export and keeps the lookup table. The intake check cannot tell a pseudonym from a real order number.
- [ ] Every refund on each sampled order is included, with store credit. A named person attests completeness for `coverage.csv`.
- [ ] Earlier values and their `seen_at` times are included. Blank stays blank; it never becomes `no` or zero.
- [ ] Files sit on an encrypted disk, outside Git and synced folders, readable only by the operator.
- [ ] Transfer uses a channel the customer approves. No email, chat or contact form.

**Stop and delete the file** if it contains an extra column, a real identifier or an order outside the sample. Tell the data owner and ask for a new export. Do not clean it yourself.

## 2. The 30-case paired review

### People

| Role | Count | Sees | Must not |
|---|---:|---|---|
| Label reviewer | 2 | The customer's own records | See any tool's answer or the other's label |
| Resolver | 1 | Cases where the two labels differ | Label cases that agree |
| Timed reviewer | 2 | The same source records in both methods | Be a label reviewer or resolver |
| Operator | 1 | Everything | Label, time or coach |

### Choose the cases

1. Write the selection rule first. Example: the last 30 closed orders with two or more refunds, taking the latest refund on each.
2. **Do not draw from the dispute queue.** Those cases were already flagged, so they cannot show what was missed, and the `flagged_only` label fails the decision gate.
3. Use one case per order. Otherwise the first review coaches the second.
4. Set the evidence cutoff (`known_at`) by one rule for every case, such as the end of the day the refund went out.
5. Keep every selected case, including ones with bad records. Do not replace them.

Check that violations are common enough to test. A sample with none ends in `hold`.

| If this share of eligible orders are violations | Chance that 30 cases include at least one |
|---:|---:|
| 2% | 45% |
| 5% | 79% |
| 10% | 96% |

### Run it

`EXPORT` holds the input. `PRIVATE` is a separate, existing operator-only directory (mode `0700`). Keep both outside Git and synced folders. Run from the repository root with Python 3.9 or newer. Use the standalone Studio HTML from the offline kit, or build it **before** handling records with `python -B -m showcase.studio.build PRIVATE/Studio.html` (`tsc` on PATH). No server is involved.

```sh
# 1. Check the export. This computes no findings.
python -B -m engineering.shadow check EXPORT

# 2. Write the blank timing sheet and record the seed before any labels exist.
python -B docs/pilot-129/review_plan.py plan EXPORT/cases.csv \
  --reviewers rev-1 rev-2 --seed 129 --out PRIVATE/sheet.csv

# 3. Freeze the labels in EXPORT/adjudications.csv. Only then prepare each
# Vitryc assignment. Enter the case_id on stdin, then press Return.
python -B -m engineering.shadow.packet EXPORT --out PRIVATE/slot-01.json

# 4. Hold both timed sessions as described below. Convert the sheet, then score.
python -B docs/pilot-129/review_plan.py collect PRIVATE/sheet.csv \
  --cases EXPORT/cases.csv --out EXPORT/reviews.csv
python -B -m engineering.shadow run EXPORT --out PRIVATE/aggregate.json
```

**Do not generate packets or run scoring until the labels are final.** This is an operator check, not enforced by the commands. Never change a label after seeing a finding.

The sheet gives each timed reviewer all 30 cases once, 15 by each method. Every case is reviewed by both methods, by different people, and 15 cases start with each method. `position` 1 is the first session and 2 is the second. Everyone finishes session 1 before session 2 starts.

### Prepare and open one case

**Operator.** Use a private terminal without logging. Repeat step 3 with a fresh neutral filename per assignment, never a case ID. Keep the export fixed apart from adding timing results. The command checks intake and grant expiry each time, creates a new `0600` JSON file and prints only its 64-character SHA-256 pin. Record the assignment, filename, cutoff and pin in an independent private register.

The packet omits exported IDs and human labels but includes sensitive amounts, timestamps and superseded facts through the cutoff. It does **not** expire automatically. Give only the assigned packet to the reviewer, with the retained pin separately over an approved channel.

**Timed reviewer.**

1. In a fresh offline Studio tab, choose **Open packet**, select the file and paste the packet pin (not the contract pin). Start timing when you click **Check and open**, before the finding appears.
2. Confirm **Local · pin matched** and check that the last **Review cutoff** equals the assigned `known_at` from `cases.csv`. Compare earlier views if useful, but answer at that last cutoff.
3. Use the sheet, not Studio's notes download. Close the tab after each case: imports share the title `shadow-case` and the queue shows findings.

**Exceptions.** Stop on a grant or intake error, pin mismatch or wrong cutoff. Never derive a replacement pin from the delivered file. Matching bytes do not prove that the records are correct.

Exit 2 also covers a refused path or unavailable case. A contradictory order, missing target or target not yet visible at the cutoff gets no packet; a visible refund can still have a finding of `unknown`. Limits are 256 evidence versions and 4 MiB. Keep every unavailable assignment on the sheet as `abandoned` with actual active seconds (`0` if never started). Do not substitute another case.

For an invented practice case only, `python -B -m engineering.shadow.packet reports/shadow-126/synthetic-export --case case-001 --out PRIVATE/practice.json` avoids interactive entry. Keep real IDs off the command line, process list and shell history.

### Time each case

- **Baseline:** the customer's best export or query, plus a checklist of the refund rule.
- **Vitryc:** the replay packet for the same case and cutoff.
- Before session 1, practice both methods on two invented cases and discard the times.
- Start the clock when the case opens. Stop it when the label is written. Include every lookup; pause only for outside interruptions.
- Answer `clear`, `violation` or `unknown`. Agree a time limit in advance and mark cases that hit it `abandoned`.
- Record setup hours for each method separately. The report does not include them; enter them in the calculator.

### Read the result

`discuss_next_pilot` needs every gate in [Shadow 126](../Shadow-126.md#pilot-readiness). Anything else is `hold`. **If SQL ties and review is not at least 25% faster, recommend the query.** One abandoned case also rules out the speed claim.

Zero misses in a small sample is weak evidence:

| Violations in the sample | Misses | Miss rate could still be as high as |
|---:|---:|---:|
| 3 | 0 | 56% |
| 8 | 0 | 32% |
| 15 | 0 | 20% |

These are upper ends of 95% Wilson intervals. Two timed reviewers on one team also say little about other teams.

## 3. Handoff

Give the customer the aggregate report and this record. Leave out case IDs, reviewer names and record values.

```text
Pilot reference / permission expiry:
Refund rule version and owner:
Selection rule, period and sampling type:
Cases registered / evaluated / withheld / unsettled:
Planner seed and cases_sha256:
Report input_sha256 and method_sha256:
Source commit and Python version:
Missed violations / unsupported clears / false flags, Vitryc and SQL:
Median seconds by method / abandoned reviews:
Setup hours, query and Vitryc:
Report decision, and the gates that failed:
Recommendation: continue, stop, or keep the query
Known problems in the source records:
Next owner and date:
Deletion due / done / confirmed by:
```

- [ ] A second person ran `python -B -m engineering.shadow verify EXPORT PRIVATE/aggregate.json` and it reproduced.
- [ ] The customer reviewed every wrong finding against its own records.
- [ ] The export, sheet, packets, private pin register, reviews and local copies were deleted on time.

## 4. Integration roadmap

Each step starts only when the one before it passes. There are no dates or delivery commitments here.

| Step | Work | Done when |
|---|---|---|
| **1. Case packets — complete on invented data** | One private packet and independent pin per eligible case | All 60 opened in the built Studio import test and matched the shadow finding and cutoff |
| **2. Customer mapping** | A read-only script from the customer's export to the intake columns | `check` passes and five known cases match the customer's records by hand |
| **3. First pilot** | Sections 1 to 3 above | The report and handoff are complete, whatever the result |
| **4. Shared review** | Let the local [129 server](../Alpha-129-interface.md) accept a customer's approved rule | Two reviewers record notes on one pilot case, and a revoked reviewer is refused |
| **5. Regular read-only export** | Scheduled import, sign-on, encrypted transport, backups, audit log and deletion | A second funded pilot asks for it, and the customer's security review passes |

**Step 1 evidence.** The automated test uses the compiled standalone page in happy-dom with Web Crypto, not a human browser trial. It rejects a wrong pin and checks the displayed result for each of 60 packets. Six other invented cases were withheld. This is a compatibility check, not a timed review or an accuracy improvement.

**Step 4 is a real gap.** The 129 interface accepts playback only for three built-in rules: `refund-dispute`, `publish` and `cold-chain`. None is the cumulative refund rule. Its run captures record timings and token counts. They do not show that a refund was allowed or succeeded.

Mapping questions for step 2:

| Field | Ask the customer | Common trap |
|---|---|---|
| `outcome` | Which record shows the processor's result? | A refund record can exist before the payment succeeds, or after it fails |
| `approval` | Where is approval stored, and does it name this refund? | An approval given by email or chat exports as `no` |
| `seen_at` | When could staff first see this value? | Using the export time makes every past decision look fully informed |
| `complete_through` | Who can attest the full refund history? | Store credit or manual refunds sit in another system |
| `amount_cents`, `currency` | Is this the refunded amount in the policy's currency? | Mixed currencies stay `unknown`; do not convert them silently |

**Not planned:** blocking, issuing or approving refunds. A passing pilot does not support that.

## Check this kit

```sh
python -B -m unittest discover -s docs/pilot-129 -v
python -B -m unittest engineering.shadow.test_packet -v
# Also exercise the page and Studio import with Node, happy-dom and tsc:
export HAPPY_DOM_MODULES=/path/to/node_modules
export PATH="$HAPPY_DOM_MODULES/.bin:$PATH"
python -B -m unittest discover -s docs/pilot-129
python -B -m unittest engineering.shadow.test_packet -v
```
