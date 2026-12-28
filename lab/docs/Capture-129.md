# Private capture · Build 129

`vitryc.capture` records **how an attempt ran**, not whether its answer was correct or its actions were authorized. An `ok` tool span is not proof of an external effect. Captures are self-reported metadata, not verified evidence, a policy verdict or a playback.

## Try it offline

From the source root with Python 3.9+:

```sh
python -B -m examples.capture_129
python -B -m examples.capture_129 --failure
```

Each prints one JSON document with a new synthetic run ID. The first shows a tool and model succeeding. The second shows a model timeout followed by a successful fallback; the run still reports `error`. Sub-millisecond work shows `0` ms. Neither example contacts a provider or Studio, writes a capture file, or requires a token.

## Wrap your own code

```python
from uuid import uuid4
from vitryc.capture import observe, validate

with observe(str(uuid4()), source="orders") as run:
    with run.span("lookup", kind="tool"):
        order = lookup_order()       # your existing code
    with run.span("summarize", kind="model") as span:
        response = summarize(order)  # your existing code
        span.openai(response)        # optional; final response with usage

capture = run.export()
assert validate(capture) == capture
```

- Use a **new opaque run label per execution**. `run`, `source` and span `name` are sent verbatim. Use fixed non-sensitive labels, not user input, account IDs, URLs, credentials or model-generated text. The ASCII pattern `[A-Za-z0-9][A-Za-z0-9_.:/-]{0,95}` limits syntax, not sensitivity. Timing and volume can also be sensitive.
- A span covers the code inside its block. Use `kind="model"`, `"tool"` or `"step"` (default). Ordinary `with` also works around `await`. Finish all spans in the same run before exporting. Nested spans appear in entry order; durations include nested work and are not additive. Use a separate run per request, not a global shared recorder.
- An exception leaving a span marks it `error` and propagates unchanged. Catch it **outside** that span if you need a fallback. If an error is returned as data or caught inside the block, call `span.fail()`. Failure is sticky, including across retries. An exception leaving the run also marks it `error`, even if it happens between successful spans. No exception messages or tracebacks enter the document.
- `run.export()` returns a fresh validated dictionary after the outer `with` ends. `validate(obj)` checks an already decoded object and returns a detached copy or raises `ValueError`; extra fields are rejected, not scrubbed. An empty or overlong run fails on export, not during exception unwinding. A 257th span is refused at entry. Avoid exporting or submitting in an unguarded `finally` that could replace your application's exception.
- [Wire format](Alpha-129-interface.md): 1–256 spans, whole monotonic elapsed milliseconds (0–86,400,000), nullable integer token counts (0–1,000,000,000 per field). `None` means unreported, not zero. No automatic file writes, network interception, SDK patching, background tasks or implicit submission.

## Optional result adapters

Call **one** matching method inside a span after your own call finishes. Use a trusted SDK result object or a decoded provider dictionary. No vendor import is required. These methods inspect only the indicated metadata, do not stringify or retain responses, and do not verify the full provider protocol. Do not pass untrusted Python objects with executable properties.

| Method | Expected result |
| --- | --- |
| `span.openai(response)` | Chat Completions `usage.prompt_tokens` / `completion_tokens`, or Responses `usage.input_tokens` / `output_tokens`. Explicit error, failed, cancelled or incomplete results mark failure. |
| `span.anthropic(message)` | Messages `usage.input_tokens` / `output_tokens`, without adding separate cache categories. An error envelope marks failure. |
| `span.ollama(response)` | Final generate/chat response with `done=True`, `prompt_eval_count` and `eval_count`, or an error envelope. |
| `span.langchain(message)` | Final `AIMessage.usage_metadata` with `input_tokens` / `output_tokens`. |
| `span.mcp(result)` | **Tool** span. MCP `CallToolResult` with a `content` list and optional boolean `isError`, directly or in a JSON-RPC 2.0 result. `isError=True` or an RPC error marks failure. No content items are inspected. |

The first four require **model** spans. Pass the terminal result, not each stream chunk. Missing or malformed required counts, wrong span kinds and unsupported shapes raise `ValueError`. If a provider omits usage, skip the adapter or set known values manually with `span.tokens(input_tokens=12, output_tokens=None)`. For an optional integration that must never interrupt business logic, catch adapter `ValueError` inside the span and decide whether to flag the attempt. Counts are reported, not estimated, normalized for billing or accumulated across calls.

For an **existing offline OTLP/JSON export**, use `from vitryc.capture import from_otlp` and `capture = from_otlp(decoded_export, run="sample-42")`. Supply a bounded, single-trace `resourceSpans → scopeSpans → spans` document with nonzero hex trace/span IDs (32/16 digits), unique span IDs, decimal-string `startTimeUnixNano` and `endTimeUnixNano`, and explicit numeric `status.code` 1 (OK) or 2 (ERROR). Missing/UNSET status is rejected rather than called success. The converter uses export order, generated `step` names (`span-1`, …), the earliest start to latest end, and source `otlp` by default. It discards original names, IDs, absolute timestamps, links, messages and attributes, including token attributes. This is not a collector or graph import.

## Explicit local submission

Inspect the exported dictionary first. Only submit to a Studio instance **you trust and started**; plain loopback HTTP does not authenticate the listening process. Use a project-scoped writer token, not a provider API key. In an interactive terminal, with `capture` from above:

```python
from getpass import getpass
from vitryc.capture import submit

receipt = submit(
    capture,
    base_url="http://127.0.0.1:8765",  # replace with your local Studio origin
    project=input("Project UUID: ").strip(),
    token=getpass("Local writer token: "),
)
print(receipt["id"], receipt["pin"])
```

Only bare HTTP origins on `127.0.0.1`, `localhost` (pinned to IPv4 loopback) or `[::1]` are accepted, with an optional port and trailing slash. No proxy, redirects, cookies or automatic retries. The bearer token goes in the authorization header only. Keep credentials out of labels, command lines, logs, debugger dumps and source files.

`submit` validates before opening a connection, then POSTs once to `/api/projects/<uuid>/captures` with a five-second socket timeout. It requires a case UUID and a SHA-256 pin matching the canonical JSON it sent. A matching pin checks byte agreement, not provenance. Bad arguments raise `ValueError`; `SubmissionError.status` is the HTTP failure code (e.g. `409` for conflicting run reuse) or `None` for transport/receipt failure. No server response text is included. If delivery is uncertain, retry **the same exported document**, not a new measurement under the same run ID.

[Offline example](../examples/capture_129.py) · [Focused checks](../tests/test_capture.py): `python -B -m unittest tests.test_capture`. HTTP tests exercise the standard client against an in-memory socket double; no live endpoint or third-party SDK is tested.
