"""Read-only Vitryc tools over MCP stdio. The official SDK is optional."""

import argparse
from importlib import import_module
from pathlib import Path
import sys
from typing import Annotated, Optional

from vitryc import Vitryc, use_cases
from vitryc.adapters import _fields
from vitryc.playback import MAX_CLOCK
from vitryc.settings import load
from vitryc.types import Document


def _verify(
    starters: tuple[str, ...],
    starter: str,
    at: int,
    known: int,
    trace: Optional[Document] = None,
    *,
    parameters: Optional[Document] = None,
) -> Document:
    # Vitryc.starter also accepts paths. Never pass it an unchecked tool argument.
    if starter not in starters or starter not in use_cases.templates():
        raise ValueError("Choose a starter returned by list_starters")
    if type(at) is not int or type(known) is not int or not 0 <= at <= known <= MAX_CLOCK:
        raise ValueError("Expected safe integer cutoffs: 0 <= at <= known")
    client, contract, example = Vitryc.starter(starter, parameters=parameters)
    if trace is not None:
        _fields(trace, "run", "model", "events")
    finding = client.verify(
        example if trace is None else trace, contract=contract, at=at, known=known
    )
    # Label sample results and keep raw event facts out of the model context.
    return {
        "source": "example" if trace is None else "trace",
        **{key: value for key, value in finding.items() if key != "events"},
    }


def main(config: Optional[Path] = None) -> int:
    """Run until the local client closes stdin. Reserve stdout for MCP messages."""
    try:
        settings = load(config)
        starters = settings.starters
    except (OSError, ValueError) as exc:
        print(f"Invalid Vitryc configuration: {exc}", file=sys.stderr)
        return 2
    try:
        fastmcp = import_module("mcp.server.fastmcp")
    except ModuleNotFoundError as exc:
        if exc.name != "mcp":
            raise
        print("Install the optional MCP SDK: python -m pip install 'mcp>=1.30,<2'", file=sys.stderr)
        return 2

    server = fastmcp.FastMCP("Vitryc")
    hints = import_module("mcp.types").ToolAnnotations(readOnlyHint=True, openWorldHint=False)
    # Prevent Pydantic from coercing true or false into a time of 1 or 0.
    cutoff = import_module("pydantic").Field(strict=True, ge=0, le=MAX_CLOCK)

    @server.tool(annotations=hints)
    def list_starters() -> Document:
        """List the built-in starter names allowed by the local operator."""
        return {"starters": list(starters)}

    @server.tool(annotations=hints)
    def verify_example(
        starter: str, at: Annotated[int, cutoff], known: Annotated[int, cutoff]
    ) -> Document:
        """Check a built-in sample at inclusive occurrence (at) and observation (known) cutoffs."""
        return _verify(starters, starter, at, known, parameters=settings.policies.get(starter))

    @server.tool(annotations=hints)
    def verify_trace(
        starter: str, trace: Document, at: Annotated[int, cutoff], known: Annotated[int, cutoff]
    ) -> Document:
        """Check {run, model, events} against a starter's contract.

        Occurrence (at) and observation (known) cutoffs are inclusive.
        """
        return _verify(
            starters, starter, at, known, trace, parameters=settings.policies.get(starter)
        )

    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Operator-owned Vitryc configuration")
    raise SystemExit(main(parser.parse_args().config))
