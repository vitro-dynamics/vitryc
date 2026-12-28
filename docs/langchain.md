# Capture a LangChain or LangGraph run

`observe_langchain` records timing, outcome and token counts through LangChain's callback API. LangGraph uses the same callbacks, so graph runs, nodes, tools and models appear without changes to the graph.

```python
from uuid import uuid4
from vitryc.integrations.langchain import observe_langchain

labels = {"gather": "gather", "ChatOpenAI": "answer-model"}
with observe_langchain(uuid4().hex, source="my-app", labels=labels) as capture:
    result = graph.invoke(inputs, config={"callbacks": capture.callbacks})
metadata = capture.export()
```

To use centrally managed names, set `options = vitryc.settings.load(Path("vitryc.json")).langchain` after importing `vitryc.settings` and `Path` from `pathlib`. Pass `source=options.source, labels=options.labels` instead of defining names in your code. Supply a unique run ID. Use a new block for each invocation. For `stream` or `astream`, consume the whole stream inside the block. Export after the block closes. If the invocation raises, the exception reaches your code unchanged and `export()` still works afterwards.

## Try it offline

The example uses a local synthetic tool, a fake model and a compiled `StateGraph`. It needs no provider, credentials or paid calls. From the repository root:

```sh
make setup-integrations
poetry run python -m examples.integrations.langchain_graph --config vitryc.json --failure > capture.json
```

In Studio choose **Import → Captured run** and select `capture.json`. Without `--failure` the tool succeeds. To save your own capture, write `json.dumps(metadata)` to a file. Sending it to Studio is a separate, explicit call to `vitryc.capture.submit`.

Tested with Python 3.12, langchain-core 1.9.7 and langgraph 1.3.6. Other versions are untested. Neither package is a required SDK dependency, and importing the module does not load them.

## What is stored

| Stored | Not stored |
| --- | --- |
| Your run ID, source and labels | Prompts, messages, tool input and output, graph state |
| Kind: model, tool or step (retrievers are steps) | Exception types and messages |
| ok or error, duration in milliseconds | LangChain metadata, tags, thread and run IDs |
| Input and output tokens from `usage_metadata` | Runnable names missing from `labels` |

Only names listed in `labels` are replaced with your text. Everything else becomes `step-1`, `tool-2` or `model-3`, numbered by position. Labels are stored, so keep them non-sensitive.

LangSmith is separate. If tracing is enabled in your environment, LangChain may send run content there regardless of Vitryc. The example turns it off with `langsmith.tracing_context(enabled=False)`.

## Read the result carefully

- **Recovered failures:** a failed attempt marks the capture as error, even when a fallback succeeds.
- **Pauses:** LangGraph interrupts and routing signals are not failures. A graph waiting for approval is recorded as ok, so check the graph result to see whether it finished. Resuming is a new invocation and needs a new capture.
- **Handled tool errors:** a `ToolMessage` with an error status is recorded as error. A tool that returns its error as plain text looks successful.
- **Tokens:** missing usage stays empty, as does usage for a response with several candidates. LangChain cache hits can repeat the original counts.
- **Unfinished work:** spans still open when the block closes are marked error. Later callbacks are ignored.
- **Limits:** a capture holds 1 to 256 spans. `export()` raises an error for an empty or longer run instead of truncating it.
