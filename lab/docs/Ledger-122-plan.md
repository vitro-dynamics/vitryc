# 122 · Transcribe to a typed ledger, let code decide

Follows the failed agreement gate in [120](Hard-120-plan.md). Fixed before any final inference; the 48 final subjects were committed earlier (`a96de7f`), before any 122 prompt existed or ran.

**Cases.** 12 domains × 4 new synthetic subjects × one true and one tempting false claim = 96. New wording, distractors, reversals, cancelled events, boundary values. Reference values come from the generator, not the executor. Same team wrote the cases, ledger formats and code, with knowledge of both. This is a prospective synthetic test, not external validation.

**Method.** Qwen3-4B sees evidence and the question with a blank, never either proposed value or a label. It writes one JSON ledger per subject. Code rejects ledgers with any value absent from the text, checks structure, computes the answer and compares it with the claim. Anything unusable goes to review. The domain is trusted input, as in 118 and 120.

**Arms, same 96 claims.** `rules120`: the exact 120 path, evidence-first with its closed grammars. `direct`: evidence-first one-token answer on everything. `reason`: up to 40 words of reasoning with the same domain advice; if no answer is parsed, one forced A/B readout. `ledger`: primary. `confirmed`: ledger released only if `direct` agrees. The ledger arm also gets a worked example and a domain-specific format, which `reason` does not; it uses 48 calls against 96.

**Gates.** Improvement: ledger has more correct than the best of `rules120`, `direct`, `reason`, with zero false supports. All green: ledger 8/8 in every domain. Reviews, malformed output, deadline cuts and missing outcomes all count as not correct. Every domain and arm is reported whatever happens.

**Limits.** CPU BF16, 4 threads, greedy, no retries, no new batches after 390 s. No prompt, case, executor or gate change after the final starts.

**Development.** One 12-subject set with separate wording. First run, placeholder formats: ledger answered 7/12 subjects correctly, 1 wrongly, 4 to review. Formats were replaced by worked examples: 11/12, 0 wrong, 1 to review (a discount filed as a charge). The math advice then gained "such as discounts, coupons and payments already made", and batch size went from 16 to 48; neither was rerun. On development claims `direct` and `reason` were not tuned. Both logs are kept.
