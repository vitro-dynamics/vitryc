"""Select a local versioned contract separately from a source's assertions."""

from copy import deepcopy
from graphlib import TopologicalSorter
from pathlib import Path

from vitryc.adapters import _fields, _id, document
from vitryc.rules.policy import evaluate
from vitryc import workspace

_REGISTRY = document(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))


def _check_registry(registry, *, single_target=True):
    if not isinstance(registry, dict) or not 1 <= len(registry) <= 64:
        raise ValueError("Supply 1–64 named contracts")
    for key, spec in registry.items():
        _id(key)
        _fields(spec, "description", "target", "policies", "requirements")
        _id(spec["description"])
        policies = spec["policies"]
        if not isinstance(policies, dict) or not 1 <= len(policies) <= 32:
            raise ValueError("Supply 1–32 policies per contract")
        for name, policy in policies.items():
            _id(name)
            _fields(policy, "rules", "known")
            evaluate(policy["rules"], policy["known"])
        nodes = spec["requirements"]
        if not isinstance(nodes, dict) or not 1 <= len(nodes) <= 256:
            raise ValueError("Supply 1–256 contract requirements")
        if _id(spec["target"]) not in nodes:
            raise ValueError("Undeclared contract root")
        parents = {}
        for node, rule in nodes.items():
            _id(node)
            _fields(rule, "agent", "policy", "requires")
            _id(rule["agent"])
            if _id(rule["policy"]) not in policies:
                raise ValueError(f"Undeclared policy for {node}")
            refs = rule["requires"]
            if (
                not isinstance(refs, list)
                or any(_id(ref) not in nodes for ref in refs)
                or len(refs) != len(set(refs))
            ):
                raise ValueError("Unknown or duplicate contract dependency")
            parents[node] = refs
        order = tuple(TopologicalSorter(parents).static_order())
        if not single_target:
            # The original refund demo also exposes independent notify/tag targets.
            continue
        reachable = {spec["target"]}
        for node in reversed(order):
            if node in reachable:
                reachable.update(parents[node])
        if reachable != nodes.keys():
            raise ValueError("Contract requirements must be reachable from the target")


_check_registry(_REGISTRY, single_target=False)


def load(path):
    """Only the operator may load contracts. Never accept policy code from an event."""
    return project_registry(document(Path(path).read_text(encoding="utf-8")))


def project_registry(registry):
    if registry != {}:  # A restored built-ins-only project has no custom contracts.
        _check_registry(registry)
    if _REGISTRY.keys() & registry.keys():
        raise ValueError("Project contract IDs cannot override built-ins")
    return registry


def get(key):
    key = _id(key)
    registry = _REGISTRY if key in _REGISTRY else workspace.current.get().contracts
    if key not in registry:
        raise ValueError("Unknown evidence contract")
    return deepcopy(registry[key])


def catalog():
    result = []
    for key in (*_REGISTRY, *workspace.current.get().contracts):
        item = get(key)
        requirements = []
        for node, spec in item["requirements"].items():
            policy = item["policies"][spec["policy"]]
            checks = evaluate(policy["rules"], policy["known"])["checks"]
            fields = sorted({field for check in checks for field in check["missing"]})
            requirements.append({"id": node, **spec, "fields": fields})
        result.append(
            {
                "id": key,
                "description": item["description"],
                "target": item["target"],
                "requirements": requirements,
            }
        )
    return result


def bind(doc, contract):
    """Accept a minimal trace, a legacy run with matching rules or an already bound bundle."""
    spec = get(contract)
    if isinstance(doc, dict) and "engine" not in doc:
        _fields(doc, "run", "model", "events")
        if not isinstance(doc["events"], list) or not all(
            isinstance(row, dict) for row in doc["events"]
        ):
            raise ValueError("Supply a list of event objects")
        events = [{"requires": [], "links": [], **row} for row in doc["events"]]
        doc = {**doc, "engine": "dag-v1", "policies": spec["policies"], "events": events}
    if isinstance(doc, dict) and doc.get("engine") == "dag-v1":
        _fields(doc, "run", "model", "engine", "events", "policies")
        doc = {
            **doc,
            "engine": "contract-v1",
            "contract": contract,
            "requirements": spec["requirements"],
            "root": spec["target"],
        }
    _fields(doc, "run", "model", "engine", "events", "policies", "contract", "requirements", "root")
    if (
        doc["contract"] != contract
        or doc["engine"] != "contract-v1"
        or doc["policies"] != spec["policies"]
        or doc["requirements"] != spec["requirements"]
        or doc["root"] != spec["target"]
    ):
        raise ValueError("Trace cannot replace the selected contract or its policies")
    return doc


def gaps(spec, selected, required):
    """Check visible assertions only; a required edge is not itself evidence of a link."""
    missing, conflicts = [], []
    for key in sorted(required & selected.keys()):
        row = selected[key]
        rule = spec["requirements"][key]
        for field in ("agent", "policy"):
            if row[field] != rule[field]:
                conflicts.append(f"{key}: unexpected {field}")
        expected = set(rule["requires"])
        actual = set(row["requires"])
        for parent in sorted(expected - actual):
            link = f"{key} requires {parent}"
            if parent in row["links"]:
                conflicts.append(link + " but recorded as context")
            else:
                missing.append(link)
        for parent in sorted(actual - expected):
            conflicts.append(f"{key}: undeclared dependency {parent}")
    return missing, conflicts


def claim(doc, contract, at, known):
    """Always evaluate the operator-selected root, never a target selected by the trace."""
    from vitryc.journal.history import snapshot

    return snapshot(bind(doc, contract), get(contract)["target"], at, known)


def preview(request):
    """Draft-only simulation. Never expose draft policies to the installed registry or journal."""
    _fields(
        request, "id", "description", "target", "requirements", "policies", "trace", "at", "known"
    )
    key = _id(request["id"])
    if key in workspace.current.get().contracts:
        raise ValueError("Choose a new contract ID rather than replacing an installed version")
    if not isinstance(request["requirements"], list):
        raise ValueError("Expected requirement rows")
    requirements = {}
    for row in request["requirements"]:
        _fields(row, "id", "agent", "policy", "requires")
        name = _id(row["id"])
        if name in requirements:
            raise ValueError(f"Repeated requirement: {name}")
        requirements[name] = {k: v for k, v in row.items() if k != "id"}
    registry = project_registry(
        {
            key: dict(
                description=request["description"],
                target=request["target"],
                policies=request["policies"],
                requirements=requirements,
            )
        }
    )
    with workspace.using(workspace.Workspace(registry, None)):
        view = claim(request["trace"], key, request["at"], request["known"])
    return {"draft": True, "registry": registry, "finding": view}
