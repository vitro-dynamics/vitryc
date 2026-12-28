"""Print one synthetic Studio capture. No services, files, credentials or model required."""

import argparse
import json
from uuid import uuid4

from vitryc.capture import Capture, observe


def example(*, failure: bool = False) -> Capture:
    with observe(f"demo-{uuid4()}", source="offline-example") as run:
        with run.span("lookup", kind="tool") as tool:
            # Substitute the result of your own session.call_tool(...) here.
            tool.mcp({"content": [{"type": "text", "text": "synthetic result"}]})
        try:
            with run.span("summarize", kind="model") as model:
                if failure:
                    raise TimeoutError("This message stays in the host.")
                model.openai({"usage": {"prompt_tokens": 24, "completion_tokens": 6}})
        except TimeoutError:
            # The host chooses how to recover. The failed attempt remains visible.
            with run.span("fallback"):
                pass
    return run.export()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--failure", action="store_true", help="simulate a recovered timeout")
    print(json.dumps(example(failure=parser.parse_args().failure), indent=2))
