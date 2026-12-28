"""Domain-independent policy checks over scoped, normalized, authoritative observations."""

import operator


def _kind(value):
    if type(value) is int and value >= 0:
        return "number"
    if isinstance(value, str) and value.strip() == value and value:
        return "identifier"
    if isinstance(value, list):
        if not value:
            return "empty"
        kinds = {_kind(x) for x in value}
        if kinds == {"number"}:
            return "amounts"
        if kinds == {"identifier"}:
            return "identifiers"
    raise ValueError(
        "Use nonnegative integers, nonblank identifiers or homogeneous lists of either"
    )


# Operators are deliberately closed; a policy never contains executable code.
_SCALAR = {"number", "identifier"}
_IDS = {"identifiers", "empty"}
_OPERATORS = {
    "eq": (_SCALAR, _SCALAR, operator.eq),
    "ne": (_SCALAR, _SCALAR, operator.ne),
    "le": ({"number"}, {"number"}, operator.le),
    "lt": ({"number"}, {"number"}, operator.lt),
    "sum_le": ({"amounts", "empty"}, {"number"}, lambda a, b: sum(a) <= b),
    "in": ({"identifier"}, _IDS, lambda a, b: a in b),
    "subset": (_IDS, _IDS, lambda a, b: set(a).issubset(b)),
}


def _flat(rules, evidence):
    """Conjunction: a known failure dominates missing inputs; every pass is required."""
    if not isinstance(rules, list) or not 1 <= len(rules) <= 64 or not isinstance(evidence, dict):
        raise ValueError("Expected 1–64 rules and an evidence object")
    fields = set()
    checks = []
    for rule in rules:
        if (
            not isinstance(rule, list)
            or len(rule) != 4
            or not all(isinstance(x, str) and x.strip() for x in rule)
        ):
            raise ValueError("A rule is [description, operator, left field, right field]")
        name, op, left, right = rule
        if op not in _OPERATORS or left == right:
            raise ValueError("Expected a supported operator and two different fields")
        left_types, right_types, check = _OPERATORS[op]
        fields.update((left, right))
        missing = []
        for key, types in ((left, left_types), (right, right_types)):
            if key not in evidence:
                missing.append(key)
            elif _kind(evidence[key]) not in types:
                raise ValueError(f"Invalid type for {key} with {op}")
        status = "unknown"
        if not missing:
            a, b = evidence[left], evidence[right]
            if op in ("eq", "ne") and type(a) is not type(b):
                raise ValueError("Equality requires matching types")
            status = "clear" if check(a, b) else "violation"
        checks.append({"check": name, "status": status, "missing": missing})
    if set(evidence) - fields:
        raise ValueError("Only include fields referenced by the policy")
    missing = sorted(fields - evidence.keys())
    failed = any(c["status"] == "violation" for c in checks)
    return {
        "status": "violation" if failed else "unknown" if missing else "clear",
        "checks": checks,
        "next": [] if failed else missing,
    }


def evaluate_observed(rules, evidence):
    """Original observation-only semantics for pinned histories and finite planners.

    `checks` audits every leaf, including inactive branches. Only `next` lists
    missing fields that can still matter under this conservative evaluation.
    """
    if not isinstance(rules, dict):
        return _flat(rules, evidence)
    if not isinstance(evidence, dict):
        raise ValueError("Expected an evidence object")
    checks, fields = [], set()

    def visit(node, depth):
        if depth > 12 or len(checks) >= 64:
            raise ValueError("Policy exceeds depth 12 or 64 checks")
        if isinstance(node, list):
            if len(node) != 4 or not all(isinstance(x, str) for x in node):
                raise ValueError("Expected a four-string comparison")
            fields.update(node[2:])
            result = _flat([node], {k: evidence[k] for k in node[2:] if k in evidence})
            checks.extend(result["checks"])
            return result["status"], set(result["next"])
        if not isinstance(node, dict) or len(node) != 1:
            raise ValueError("Expected a single all, any or if group")
        op, children = next(iter(node.items()))
        if op not in ("all", "any", "if") or not isinstance(children, list) or not children:
            raise ValueError("Expected nonempty all, any or if")
        if op == "if" and len(children) != 3:
            raise ValueError("Use if: [condition, then, else]")
        parts = [visit(child, depth + 1) for child in children]
        if op == "if":
            (condition, _), yes, no = parts
            if condition != "unknown":
                return yes if condition == "clear" else no
            if yes[0] == no[0] != "unknown":
                return yes
        else:
            stop, default = ("violation", "clear") if op == "all" else ("clear", "violation")
            if any(s == stop for s, _ in parts):
                return stop, set()
            if all(s == default for s, _ in parts):
                return default, set()
        return "unknown", set().union(*(keys for _, keys in parts))

    status, needed = visit(rules, 0)
    if set(evidence) - fields:
        raise ValueError("Only include fields referenced by the policy")
    return {"status": status, "checks": checks, "next": sorted(needed)}


# One bit per assignment of *predicates*, not per possible field value. At most
# 65,536 bits per mask; larger expressions retain the observation-only result.
_MAX_PREDICATES = 16


def _predicate(rule):
    """Normalize exact complements without assuming a field has only two values."""
    _, op, left, right = rule
    if op in ("eq", "ne"):
        return ("eq", *sorted((left, right))), op == "ne"
    if op == "le":
        # a <= b iff NOT (b < a) for the validated integer operands.
        return ("lt", right, left), True
    return (op, left, right), False


def _compatible_types(leaves, evidence):
    """There must be at least one well-typed completion, even in inactive arms."""
    domains = {}
    equal_types = {}
    for _, op, left, right in leaves:
        for key, allowed in zip((left, right), _OPERATORS[op][:2]):
            if key not in domains:
                domains[key] = {_kind(evidence[key])} if key in evidence else set(allowed)
            domains[key].intersection_update(allowed)
        if op in ("eq", "ne"):
            equal_types.setdefault(left, set()).add(right)
            equal_types.setdefault(right, set()).add(left)
    while domains:
        key, possible = domains.popitem()
        todo = [key]
        while todo:
            for other in equal_types.get(todo.pop(), ()):
                if other in domains:
                    possible.intersection_update(domains.pop(other))
                    todo.append(other)
        if not possible:
            return False
    return True


def _leaves(node):
    if isinstance(node, list):
        yield node
    else:
        for child in next(iter(node.values())):
            yield from _leaves(child)


def _table(node, values, full):
    """Evaluate every assignment in parallel. One input mask per audited leaf."""
    if isinstance(node, list):
        return next(values)
    op, children = next(iter(node.items()))
    if op == "if":
        condition, yes, no = (_table(child, values, full) for child in children)
        return (condition & yes) | ((full ^ condition) & no)
    result = full if op == "all" else 0
    for child in children:
        mask = _table(child, values, full)
        result = result & mask if op == "all" else result | mask
    return result


def evaluate(rules, evidence):
    """Refine an undecided policy using shared comparisons, never invented facts.

    Every valid completion yields one row of the table. Distinct predicates may
    have additional correlations, so a mixed table can still be conservative.
    """
    result = evaluate_observed(rules, evidence)
    if result["status"] != "unknown":
        return result
    tree = rules if isinstance(rules, dict) else {"all": rules}
    leaves = list(_leaves(tree))
    checks = result["checks"]
    inputs = [_predicate(rule) if check["missing"] else None for rule, check in zip(leaves, checks)]
    unresolved = [item[0] for item in inputs if item is not None]
    atoms = dict.fromkeys(unresolved)
    n = len(atoms)
    # Without shared predicates, the first pass is already exact on this abstraction.
    if n == len(unresolved) or n > _MAX_PREDICATES:
        return result
    if not _compatible_types(leaves, evidence):
        return result

    full = (1 << (1 << n)) - 1
    # Bit j in low[i] is set iff assignment j has variable i false.
    low = {key: full // ((1 << (1 << i)) + 1) for i, key in enumerate(atoms)}
    values = []
    for item, check in zip(inputs, checks):
        if item is None:
            values.append(full if check["status"] == "clear" else 0)
        else:
            key, negated = item
            values.append(low[key] if negated else full ^ low[key])
    table = _table(tree, iter(values), full)
    if table in (0, full):
        return {
            **result,
            "status": "clear" if table else "violation",
            "next": [],
            "basis": "predicate_logic",
            "observed_status": "unknown",
        }
    # Pair rows differing only in one predicate. Request operands only if a
    # flip changes the result. Preserve the original leaf audit verbatim.
    needed = set()
    for i, (key, mask) in enumerate(low.items()):
        if (table ^ (table >> (1 << i))) & mask:
            needed.update(key[1:])
    return {**result, "next": sorted(needed - evidence.keys())}


def reconcile(rules, scope, events, authority):
    """External authority configuration, not a priority self-asserted by an event."""
    candidates = {}
    for event in events:
        key, source = event["field"], event["source"]
        rank = authority.get(key, {}).get(source)
        if event["scope"] != scope or rank is None or event["outcome"] != "complete":
            continue
        candidates.setdefault(key, []).append((rank, event["value"]))
    facts, conflicts = {}, []
    for key, rows in candidates.items():
        best = max(rank for rank, _ in rows)
        top = [value for rank, value in rows if rank == best]
        if any(_kind(v) != _kind(top[0]) or v != top[0] for v in top):
            conflicts.append(key)
        else:
            facts[key] = top[0]
    # Do not upgrade an unresolved source conflict into a logic-only finding.
    judge = evaluate_observed if conflicts else evaluate
    return {"evidence": facts, "conflicts": sorted(conflicts), "finding": judge(rules, facts)}
