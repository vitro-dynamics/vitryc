"""Operator-selected JSON starters. No plugin imports or automatic project writes."""

from pathlib import Path

from vitryc import workspace
from vitryc.adapters import _fields, document
from vitryc.journal import history
from vitryc.rules import contracts


def templates():
    return {p.stem: p for p in sorted(Path(__file__).parent.glob("*.json"))}


def starter(source="publish", *, parameters=None):
    """Check a named template or explicit local file before creating a project."""
    path = templates().get(source) or Path(source)
    if path.suffix != ".json":
        raise ValueError("Choose a packaged use case or supply a local .json file")
    data = document(path.read_text(encoding="utf-8"))
    _fields(data, "contracts", "trace")
    if parameters:
        # Only replace operator-owned constants. Neither rules nor event facts are configurable here.
        (spec,) = data["contracts"].values()
        changed = False
        for policy, values in parameters.items():
            if policy not in spec["policies"] or not isinstance(values, dict):
                raise ValueError(f"Unknown or invalid policy: {policy}")
            known = spec["policies"][policy]["known"]
            for key, value in values.items():
                if key not in known or type(value) is not type(known[key]):
                    raise ValueError(f"Unknown policy value or wrong type: {policy}.{key}")
                if type(value) is int and not 0 <= value <= 2**53 - 1:
                    raise ValueError("Expected a nonnegative safe integer policy value")
                if isinstance(value, str) and (not value.strip() or len(value) > 128):
                    raise ValueError("Expected a short, non-empty policy value")
                changed |= value != known[key]
                known[key] = value
        if changed:
            # The shipped description may mention the original numeric threshold.
            spec["description"] = "Does the evidence meet the configured policy? " + "; ".join(
                f"{policy}.{k} = {v}"
                for policy, rule in spec["policies"].items()
                for k, v in rule["known"].items()
            )
    registry = contracts.project_registry(data["contracts"])
    if len(registry) != 1:
        raise ValueError("A starter must contain one project contract")
    key = next(iter(registry))
    _fields(data["trace"], "run", "model", "events")
    with workspace.using(workspace.Workspace(registry, None)):
        history.validate(contracts.bind(data["trace"], key))
    return key, data


def catalog():
    result = []
    for name in templates():
        key, data = starter(name)
        result.append(
            {"name": name, "contract": key, "description": data["contracts"][key]["description"]}
        )
    return result
