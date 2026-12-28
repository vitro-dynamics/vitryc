# Refund review · read beside the sheet

- **Anchor on A.** Match the private case key to the order, refund, policy and UTC cutoff.
  *Issued* sets sequence; *seen* sets visibility. Use the last version seen by the cutoff,
  not today's status. Repeated letters are versions of one refund. Never count a replaced row.
- **Stop on a conflict.** Same refund and seen time but different facts, changed issue time,
  or one refund on two orders: **unknown** for the affected order(s). Ask for the source log.
- **Check A first (1–5).** No visible refund or processor result → **unknown**; failed →
  **clear**; missing or different currency → **unknown**. Above the per-refund limit →
  **violation**, even if approved. Otherwise explicit approval waives the order limit → **clear**.
- **Check the sum (6–8).** Add A to strictly earlier successes in policy currency. No FX,
  failed attempts or guesses about ties. Above the order limit, explicit **no** → **violation**;
  missing approval → **unknown**, even if coverage is short. At or below both limits → **clear**
  only with coverage through A's issue time and settled, same-currency, distinctly timed history.
  Otherwise **unknown**. Get the flagged record or attestation, not a present-day reconstruction.
- **Verify before signing.** No tool can detect a plausible but wrong source record or false
  completeness claim from this export alone. Compare amounts, outcomes, issue times and first
  visibility with the processor's version log, approval with the authorization log, and the full
  order count and sum with the independent settlement ledger. Check any omitted rows. Escalate
  mismatches; record your finding, rule, deciding letters and any missing evidence privately.
