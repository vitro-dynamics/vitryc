# Standalone verification

## Graph comparison and project extensions

[Graph profile](../docs/Graph-parity.md) compares selected records, contract dependencies, diagnostics and verdicts. The 0.24 journal comparator includes optional task and consumed check tables after prior row types: task rows ordered by task and version, then consumed rows ordered by run and version. Use the current comparator with 0.24 projects; older implementations omit those rows. No addition for absent tables.

## Integer-order policy v1

See [the independent Node evaluator and comparison protocol](../docs/Integer-order.md). Its scope is numeric policy logic, not arbitrary graph replay.

## Journal state v1

`python3 -I portable/check_journal.py PROJECT EXPECTED_PIN` compares an independently retained `journal_pin` with a read-only local copy. It checks equality of the covered logical records, not schema integrity, decision semantics or authorship. Stop writers and registry edits before checking. Use `doctor` as well. [Recovery procedure](../docs/Journal-recovery.md).

SHA-256 over consecutive JSON arrays, each followed by one LF including the last. Serialize with Python `json.dumps(..., ensure_ascii=True, allow_nan=False, separators=(',', ':'), sort_keys=True)` and ASCII encoding. First array: `["vitryc-journal-v1", parsedProjectContracts, databasePresent]`. If present, read one SQLite transaction and append arrays in this order:

- `["history", run, version, saved, document]` ordered by run then version. The stored document is the original text, not a parsed object.
- `["review", id, run, version, reviewer, disposition, note, created]` ordered by id, if present.
- `["approval", contract, sha256, operator, approved_utc]` ordered by contract, if present.

This excludes page layout, unrecognized tables, triggers, empty optional table presence, external files, built-in rules and software identity. Retain the version and expected pins outside the project. No cross-version equivalence of built-in rules is implied.

## Portable record v1

**Claim:** The final response bytes equal the tracking code returned by the one successful `lookup_order` call for fictional order `A17`.

The verifier checks a record without Python, Vitryc, a model, network access or npm packages. Copy `verify.mjs` alone to a machine with Node.js 18+:

```sh
node verify.mjs record.json [PIN]
```

Omit `[PIN]` or replace it with an independently trusted digest. Exit 0 means a valid record, with one JSON line on stdout: `{"verdict":"established"}`, `{"verdict":"refuted"}` or `{"verdict":"unknown"}`. Malformed input, inconsistent commitments, an incorrect verdict or a pin mismatch fail nonzero. **A refutation is not a verifier failure.**

## Reproducible example

Run from the repository root; only the producer needs Vitryc. This discloses the result object, unlike a bare runtime export.

```sh
python - <<'PY'
import json
from pathlib import Path
from vitryc import Observer
from vitryc.observation.canon import issue, pin, verify

ob = Observer("demo")
result = {"tracking_code": "CEDAR-82"}
ob.call("lookup-1", "lookup_order", {"order_id": "A17"})
ob.result("lookup-1", "lookup_order", result)
ob.finish(b"CEDAR-82")
record = issue(ob.export(), result)
Path("record.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
print(verify(record), pin(record))
PY
node portable/verify.mjs record.json 57a7e6e8a0dffff0d74a9bd011969444176be80e5a36951465d11ee18a00ef77
```

Expected checkpoint: `183d23c0513f185d78ec6e2b09b769fc1d404014455d2c4f1f0ea806fec22d62`. Expected verdict: `established`. Python `verify(record, pin=trusted_hex)` returns the recomputed label or raises `ValueError`; it accepts an already parsed object. Reject duplicate members **when parsing** (e.g. `vitryc.adapters.document` on UTF-8 text), before passing the object to Python.

## Normative profile

All objects below have **exactly** the specified members. File encoding: one UTF-8 JSON document without BOM, at most 1 MiB; reject duplicate member names at every depth, including equivalent escapes. No numbers occur. All decoded strings in valid records are printable ASCII. Input whitespace and object order are insignificant.

- Evidence: `{format, contract, trace, result, verdict}`. `format` is `argus-canon-v1`; the mathematical `contract` is `a17-tracking-v1`. Reject other versions, never downgrade.
- `trace`: `{format, run, events, checkpoint}`. Format `argus-runtime-v1`, run matching `[a-z-]{1,128}` in full, events an array of 0–256 rows in observation order.
- Let `C(x)` be UTF-8 JSON, recursively sorting object keys in ascending ASCII order, keeping array order, no optional whitespace, no escaping printable identifiers, no trailing newline. Equivalently `json.dumps(x, sort_keys=True, separators=(",", ":")).encode("utf-8")` on this domain. `H(bytes)` is SHA-256 as **64 lowercase hex characters**, `F(x) = H(C(x))`.
- Recompute `head = F(["argus-runtime-v1", run])`, then `head = F([head, event])` for **every** event, using the previous hex string, not binary digest bytes. Require final `head == checkpoint`, including for the empty history. Optional external **PIN** is `F(record)` over the entire object including `verdict`, not the checkpoint or the file's raw bytes. It is never a member of the record.

Event `kind` determines the row. Every `digest` must be 64 lowercase hex characters. The only allowed `id` and `tool` are `lookup-1` and `lookup_order`.

| kind | Members in addition to `kind,digest` | Cardinality and digest |
| --- | --- | --- |
| `call` | `id,tool` | At most one; require `F({"order_id":"A17"})`. |
| `result` | `id,tool,ok` | At most one, after that call; `ok` must be Boolean. Require `F(record.result)` even on failure. |
| `neural` | none | Any number within the limit. Opaque report commitment, counted in the chain only. |
| `response` | none | Optional; must be last. `H(raw response bytes)`, **not** a JSON string hash. |

With no result row, `record.result` must be `null`. With a row it must be an object with only the following optional members: `tracking_code` (`CEDAR-82` or `MAPLE-17`) and `color` (`blue`). A failed row may also commit `null`, as for a callback exception. No other payloads are in scope. A missing disclosure for an observed success is invalid, not an unknown verdict.

### Decision rule

After all structural and commitment checks:

1. If no successful result, no tracking code, or no response, return `unknown`. An open call is permitted, even with a response. A reply of `UNKNOWN` cannot establish a missing code.
2. Otherwise return `established` iff `response.digest == H(UTF8(result.tracking_code))`; return `refuted` otherwise. No trimming, case folding or extraction from prose. Color and neural events never decide the label.
3. Require the supplied `verdict` to match. Never treat malformed evidence as `unknown`.

**Trust boundary:** This proves agreement with the supplied commitments under SHA-256, not origin, completeness, external truth, actual tool/model execution or what caused an answer. The response and neural preimages are not included or authenticated. Anyone can replace the whole history and recompute its hashes. A separately trusted pin detects replacement since pinning; a pin supplied alongside an untrusted file provides no such assurance.

Run `python -m unittest tests.observation.test_canon` with Node on PATH for acceptance, tampering, recomputed-chain and whole-record substitution controls in both languages.
