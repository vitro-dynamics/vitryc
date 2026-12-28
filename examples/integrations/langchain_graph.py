"""Print one capture from a local LangGraph run. No provider, network, file or credential."""

import argparse
import json
from pathlib import Path
from typing import TypedDict
from uuid import uuid4

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from vitryc.capture import Capture
from vitryc.settings import load
from vitryc.integrations.langchain import observe_langchain


class State(TypedDict):
    question: str
    evidence: str
    answer: str


def example(*, failure: bool = False, config: Path | None = None) -> Capture:
    @tool
    def lookup(query: str) -> str:
        """Return synthetic evidence."""
        if failure:
            raise TimeoutError("This message stays in the host.")
        return "synthetic evidence"

    # Substitute your own chat model here.
    model = GenericFakeChatModel(
        messages=iter(
            [
                AIMessage(
                    "synthetic answer",
                    usage_metadata={"input_tokens": 24, "output_tokens": 6, "total_tokens": 30},
                )
            ]
        )
    )
    search = lookup.with_fallbacks([RunnableLambda(lambda _: "cached evidence", name="fallback")])

    def gather(state: State) -> dict[str, str]:
        return {"evidence": search.invoke({"query": state["question"]})}

    def answer(state: State) -> dict[str, str]:
        return {"answer": str(model.invoke(state["evidence"]).content)}

    builder = StateGraph(State)
    builder.add_node("gather", gather)
    builder.add_node("write", answer)
    builder.add_edge(START, "gather")
    builder.add_edge("gather", "write")
    builder.add_edge("write", END)
    graph = builder.compile(name="support-graph")

    # Only names listed here are stored. Anything else appears as step-N, tool-N or model-N.
    options = load(config).langchain
    # LangSmith is separate from Vitryc and may be enabled in the host environment.
    with tracing_context(enabled=False):
        with observe_langchain(
            f"graph-{uuid4()}", source=options.source, labels=options.labels
        ) as capture:
            graph.invoke({"question": "synthetic question"}, {"callbacks": capture.callbacks})
    return capture.export()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--failure", action="store_true", help="simulate a recovered tool timeout")
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    print(json.dumps(example(failure=args.failure, config=args.config), indent=2))
