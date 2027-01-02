"""Fluent, composable SDK builders for Vitryc business rules, contracts, and interventions.

Compiles directly to Vitryc's declarative ``contract-v1`` format and validates every
policy, dependency graph, and provider intervention boundary eagerly at build time.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import types
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

from vitryc.rules import contracts as _contracts
from vitryc.rules.policy import evaluate as _evaluate_policy

InterventionTarget = Literal[
    "tool",
    "prompt",
    "model",
    "token",
    "logit",
    "activation",
    "weight",
]

FRONTIER_TARGETS: frozenset[str] = frozenset({"tool", "prompt", "model", "token"})
OPEN_WEIGHT_ONLY_TARGETS: frozenset[str] = frozenset({"logit", "activation", "weight"})
OPEN_WEIGHT_PROVIDERS: frozenset[str] = frozenset({"huggingface", "qwen", "open_weights", "ollama", "vllm"})


_UNSET = object()
_BOOL_TRUE = "__vitryc_bool_true__"
_BOOL_FALSE = "__vitryc_bool_false__"


def _normalize_kernel_value(value: Any) -> Any:
    """Encode native booleans into unambiguous scalar tokens without colliding with ints or strings."""
    if type(value) is bool:
        return _BOOL_TRUE if value else _BOOL_FALSE
    return value


@dataclass(frozen=True)
class Rule:
    """Single deterministic check over normalized facts (never executable code)."""

    description: str
    op: Literal["eq", "ne", "le", "lt", "sum_le", "in", "subset"]
    left: str
    right: str
    _literal: Any = field(default=_UNSET, repr=False, compare=False)

    def to_list(self) -> list[str]:
        return [self.description, self.op, self.left, self.right]

    @classmethod
    def max(cls, field_name: str, limit: int, *, description: str = "") -> Rule:
        """Simple inline ceiling: ``field_name <= limit`` (nonnegative int, e.g. cents or bps)."""
        if type(limit) is not int or limit < 0:
            raise ValueError(
                f"Rule.max requires a nonnegative integer (e.g. cents, bps, or count), got {limit!r}"
            )
        return cls(
            description or f"{field_name} <= {limit}",
            "le",
            field_name,
            f"__lit_{field_name}_max",
            _literal=limit,
        )

    @classmethod
    def min(cls, field_name: str, floor: int, *, description: str = "") -> Rule:
        """Simple inline floor: ``field_name >= floor`` (nonnegative int)."""
        if type(floor) is not int or floor < 0:
            raise ValueError(
                f"Rule.min requires a nonnegative integer (e.g. cents, bps, or count), got {floor!r}"
            )
        return cls(
            description or f"{field_name} >= {floor}",
            "le",
            f"__lit_{field_name}_min",
            field_name,
            _literal=floor,
        )

    @classmethod
    def must_equal(cls, field_name: str, value: Any, *, description: str = "") -> Rule:
        """Simple inline equality: ``field_name == value`` (supports strings, ints, and booleans)."""
        return cls(
            description or f"{field_name} == {value!r}",
            "eq",
            field_name,
            f"__lit_{field_name}_eq",
            _literal=_normalize_kernel_value(value),
        )

    @classmethod
    def must_not_equal(cls, field_name: str, value: Any, *, description: str = "") -> Rule:
        """Simple inline inequality: ``field_name != value`` (supports strings, ints, and booleans)."""
        return cls(
            description or f"{field_name} != {value!r}",
            "ne",
            field_name,
            f"__lit_{field_name}_ne",
            _literal=_normalize_kernel_value(value),
        )

    @classmethod
    def allowed(cls, field_name: str, values: list[Any] | tuple[Any, ...], *, description: str = "") -> Rule:
        """Simple inline allowlist: ``field_name in values``."""
        return cls(
            description or f"{field_name} in {list(values)!r}",
            "in",
            field_name,
            f"__lit_{field_name}_in",
            _literal=list(values),
        )

    @classmethod
    def total_max(cls, field_name: str, limit: int, *, description: str = "") -> Rule:
        """Simple inline sum ceiling: ``sum(field_name) <= limit`` (nonnegative int)."""
        if type(limit) is not int or limit < 0:
            raise ValueError(
                f"Rule.total_max requires a nonnegative integer (e.g. cents or count), got {limit!r}"
            )
        return cls(
            description or f"sum({field_name}) <= {limit}",
            "sum_le",
            field_name,
            f"__lit_{field_name}_sum",
            _literal=limit,
        )

    @classmethod
    def eq(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "eq", left, right)

    @classmethod
    def equals(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "eq", left, right)

    @classmethod
    def ne(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "ne", left, right)

    @classmethod
    def not_equals(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "ne", left, right)

    @classmethod
    def le(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "le", left, right)

    @classmethod
    def at_most(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "le", left, right)

    @classmethod
    def at_least(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "le", right, left)

    @classmethod
    def lt(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "lt", left, right)

    @classmethod
    def below(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "lt", left, right)

    @classmethod
    def above(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "lt", right, left)

    @classmethod
    def sum_le(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "sum_le", left, right)

    @classmethod
    def total_at_most(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "sum_le", left, right)

    @classmethod
    def member_of(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "in", left, right)

    @classmethod
    def one_of(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "in", left, right)

    @classmethod
    def subset(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "subset", left, right)

    @classmethod
    def all_within(cls, description: str, left: str, right: str) -> Rule:
        return cls(description, "subset", left, right)


@dataclass(frozen=True)
class Policy:
    """Named bundle of deterministic ``Rule`` checks with a reusable plain-English description."""

    rules: tuple[Rule, ...]
    known: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    schema: type[Any] | None = field(default=None, repr=False, compare=False)

    def __init__(
        self,
        *rules: Rule,
        known: dict[str, Any] | None = None,
        description: str = "",
        schema: type[Any] | None = None,
    ) -> None:
        if not rules:
            raise ValueError("Policy requires at least one Rule")
        merged_known = dict(known or {})
        normalized: list[Rule] = []
        for idx, rule in enumerate(rules):
            if rule._literal is not _UNSET:
                # Bind inline literal into `known` under a unique, deterministic key.
                lit_key = rule.left if rule.left.startswith("__lit_") else rule.right
                if lit_key in merged_known and merged_known[lit_key] != rule._literal:
                    lit_key = f"{lit_key}_{idx}"
                    rule = Rule(
                        rule.description,
                        rule.op,
                        lit_key if rule.left.startswith("__lit_") else rule.left,
                        lit_key if rule.right.startswith("__lit_") else rule.right,
                    )
                merged_known[lit_key] = rule._literal
            normalized.append(rule)
        object.__setattr__(self, "rules", tuple(normalized))
        object.__setattr__(self, "known", merged_known)
        object.__setattr__(
            self,
            "description",
            description or "; ".join(r.description for r in normalized),
        )
        object.__setattr__(self, "schema", schema)

    @classmethod
    def from_dict(cls, spec: dict[str, Any]) -> Policy:
        """Load a declarative Policy from a plain JSON/dict object (``rules``, ``known``, optional ``description``)."""
        raw_rules = spec.get("rules")
        if not isinstance(raw_rules, list) or not raw_rules:
            raise ValueError("Policy dict requires a non-empty 'rules' list")
        parsed = [Rule(str(r[0]), r[1], str(r[2]), str(r[3])) for r in raw_rules]
        return cls(
            *parsed,
            known=dict(spec.get("known") or {}),
            description=str(spec.get("description") or ""),
        )

    @classmethod
    def from_spec(cls, spec: dict[str, Any], *, description: str = "") -> Policy:
        """Build a Policy from a plain shorthand dict of field rules.

        Examples::

            Policy.from_spec({
                "amount_cents": {"max": 500_000, "min": 100},
                "kyc_status": "verified",          # bare scalar -> must_equal
                "currency": ["USD", "EUR"],        # bare list   -> allowed
                "country": {"not": "NK"},          # inequality
                "daily_wires": {"total_max": 1_000_000},
                "deploy_sha": {"eq_field": "registry_latest_sha"},
            })
        """
        if not spec:
            raise ValueError("Policy spec requires at least one field check")
        compiled_rules = _compile_field_spec(spec)
        return cls(*compiled_rules, description=description)

    def override(
        self,
        *extra_rules: Rule,
        description: str = "",
        **field_overrides: Any,
    ) -> Policy:
        """Return a new Policy overriding specific fields (or appending extra ``Rule`` checks).

        Any existing rule targeting a field listed in ``field_overrides`` is replaced cleanly
        so teams can layer per-environment or per-tier overrides without copy-pasting policies.
        If this policy was created via ``policy_for(Schema, ...)``, overrides are also schema-checked.
        """
        override_fields = set(field_overrides.keys())
        kept = [r for r in self.rules if not _rule_targets_any(r, override_fields)]
        kept_fields = {r.left for r in kept} | {r.right for r in kept}
        kept_known = {k: v for k, v in self.known.items() if k in kept_fields}
        added: list[Rule] = list(extra_rules)
        if field_overrides:
            if self.schema is not None:
                _validate_spec_against_schema(self.schema, field_overrides)
            added.extend(_compile_field_spec(field_overrides))
        all_rules = [*kept, *added]
        if not all_rules:
            raise ValueError("Policy.override resulted in an empty policy")
        return Policy(
            *all_rules,
            known=kept_known,
            description=description or self.description,
            schema=self.schema,
        )

    def drop(self, *field_names: str, description: str = "") -> Policy:
        """Return a new Policy with all rules referencing ``field_names`` removed."""
        if self.schema is not None:
            hints = _schema_hints(self.schema)
            unknown = [f for f in field_names if f not in hints]
            if unknown:
                raise ValueError(
                    f"Unknown field(s) {unknown} for schema {self.schema.__name__} "
                    f"(valid fields: {', '.join(sorted(hints))})"
                )
        drop_set = set(field_names)
        kept = [r for r in self.rules if not _rule_targets_any(r, drop_set)]
        if not kept:
            raise ValueError("Policy.drop cannot remove every rule from a Policy")
        kept_fields = {r.left for r in kept} | {r.right for r in kept}
        kept_known = {k: v for k, v in self.known.items() if k in kept_fields}
        return Policy(
            *kept,
            known=kept_known,
            description=description or self.description,
            schema=self.schema,
        )

    @classmethod
    def coerce(cls, item: Policy | Mapping[str, Any]) -> Policy:
        """Normalize a ``Policy``, ``contract-v1`` dict, or shorthand spec dict into a ``Policy``.

        Single source of truth used by ``vitryc.wrap()``, ``vitryc.audit()``, and policy composition.
        """
        if isinstance(item, cls):
            return item
        if isinstance(item, Mapping):
            if "rules" in item and isinstance(item["rules"], list):
                return cls.from_dict(dict(item))
            return cls.from_spec(dict(item))
        raise TypeError(f"Expected a Policy or policy dict, got {type(item).__name__}")

    def extend(
        self,
        *extra_rules: Rule,
        description: str = "",
        **field_overrides: Any,
    ) -> Policy:
        """Extend this policy with additional rules or field overrides (readable alias for ``override``)."""
        return self.override(*extra_rules, description=description, **field_overrides)

    def __or__(self, other: Policy | Mapping[str, Any]) -> Policy:
        """Compose two policies (``base | extra``): right-hand rules override overlapping fields."""
        rhs = Policy.coerce(other)
        rhs_fields = {f for f in rhs.referenced_fields() if not f.startswith("__lit_")}
        kept = [r for r in self.rules if not _rule_targets_any(r, rhs_fields)]
        kept_fields = {r.left for r in kept} | {r.right for r in kept}
        merged_known = {k: v for k, v in self.known.items() if k in kept_fields}
        merged_known.update(rhs.known)
        desc = (
            f"{self.description}; {rhs.description}"
            if self.description and rhs.description and self.description != rhs.description
            else self.description or rhs.description
        )
        return Policy(
            *kept,
            *rhs.rules,
            known=merged_known,
            description=desc,
            schema=self.schema or rhs.schema,
        )

    def referenced_fields(self) -> set[str]:
        """Return every fact field name referenced by this policy's rules."""
        return {r.left for r in self.rules} | {r.right for r in self.rules}

    @staticmethod
    def extract_facts(run: Any) -> dict[str, Any]:
        """Extract normalized facts from a ``RunRecord`` in fail-closed trust order.

        Trust order matches ``vitryc.wrap()``:
          1. Lowest trust: proposed write/tool input kwargs
          2. Authoritative upstream ``read`` span outputs
          3. Highest trust: attached evidence facts
        """
        facts: dict[str, Any] = {}
        spans = sorted(getattr(run, "spans", ()), key=lambda s: getattr(s, "seq", 0))
        for span in spans:
            inp = getattr(span, "input", None)
            if isinstance(inp, Mapping):
                kwargs = inp.get("kwargs")
                if isinstance(kwargs, Mapping):
                    facts.update(kwargs)
                else:
                    facts.update(inp)
        for span in spans:
            if getattr(span, "effect", None) == "read":
                out = getattr(span, "output", None)
                if isinstance(out, Mapping):
                    facts.update(out)
        ev = getattr(run, "evidence", None)
        if isinstance(ev, Mapping):
            expected = ev.get("expected_facts")
            if isinstance(expected, Mapping):
                facts.update(expected)
        return facts

    def evaluate_run(self, run: Any, *, strict: bool = False) -> dict[str, Any]:
        """Evaluate this policy deterministically against a recorded or forked ``RunRecord``."""
        return self.evaluate(self.extract_facts(run), strict=strict)

    def to_dict(self) -> dict[str, Any]:
        return {"rules": [r.to_list() for r in self.rules], "known": dict(self.known)}

    def summary(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "rules": [r.description for r in self.rules],
            "known": dict(self.known),
        }

    def evaluate(self, evidence: dict[str, Any], *, strict: bool = False) -> dict[str, Any]:
        """Evaluate this policy in 3-valued fail-closed mode (`clear`, `violation`, `unknown`).

        By default (``strict=False``), extra unreferenced fields in ``evidence`` are ignored
        automatically so callers can pass raw tool outputs without leaking unreferenced PII.
        Pass ``strict=True`` to reject any field not referenced by a rule.
        """
        if strict:
            scoped = {k: _normalize_kernel_value(v) for k, v in evidence.items()}
        else:
            ref = self.referenced_fields()
            scoped = {k: _normalize_kernel_value(v) for k, v in evidence.items() if k in ref}
        known_norm = {k: _normalize_kernel_value(v) for k, v in self.known.items()}
        return _evaluate_policy([r.to_list() for r in self.rules], {**known_norm, **scoped})


def _rule_targets_any(rule: Rule, fields: set[str]) -> bool:
    return (
        (not rule.left.startswith("__lit_") and rule.left in fields)
        or (not rule.right.startswith("__lit_") and rule.right in fields)
    )


_TUPLE_OP_ALIASES: dict[str, str] = {
    "<=": "max",
    "max": "max",
    ">=": "min",
    "min": "min",
    "<": "lt",
    "lt": "lt",
    ">": "gt",
    "gt": "gt",
    "==": "eq",
    "=": "eq",
    "eq": "eq",
    "!=": "not",
    "ne": "not",
    "not": "not",
    "in": "in",
    "not_in": "not_in",
    "notIn": "not_in",
    "subset": "subset_of",
    "subset_of": "subset_of",
    "subsetOf": "subset_of",
    "total_max": "total_max",
    "totalMax": "total_max",
    "eq_field": "eq_field",
    "eqField": "eq_field",
    "ne_field": "ne_field",
    "neField": "ne_field",
    "le_field": "le_field",
    "leField": "le_field",
    "lt_field": "lt_field",
    "ltField": "lt_field",
    "ge_field": "ge_field",
    "geField": "ge_field",
    "subset_field": "subset_field",
    "subsetField": "subset_field",
}


def _is_operator_tuple(cond: Any) -> bool:
    return (
        isinstance(cond, tuple)
        and len(cond) == 2
        and isinstance(cond[0], str)
        and cond[0] in _TUPLE_OP_ALIASES
    )


def _compile_op_dict(field_name: str, ops: dict[str, Any], desc: str = "") -> list[Rule]:
    rules: list[Rule] = []
    for raw_op, val in ops.items():
        op_key = _TUPLE_OP_ALIASES.get(raw_op, raw_op)
        if op_key == "max":
            rules.append(Rule.max(field_name, val, description=desc))
        elif op_key == "min":
            rules.append(Rule.min(field_name, val, description=desc))
        elif op_key == "lt":
            if type(val) is not int or val < 0:
                raise ValueError(f"lt requires a nonnegative integer, got {val!r}")
            rules.append(
                Rule(
                    desc or f"{field_name} < {val}",
                    "lt",
                    field_name,
                    f"__lit_{field_name}_lt",
                    _literal=val,
                )
            )
        elif op_key == "gt":
            if type(val) is not int or val < 0:
                raise ValueError(f"gt requires a nonnegative integer, got {val!r}")
            rules.append(
                Rule(
                    desc or f"{field_name} > {val}",
                    "lt",
                    f"__lit_{field_name}_gt",
                    field_name,
                    _literal=val,
                )
            )
        elif op_key in ("eq", "equals"):
            rules.append(Rule.must_equal(field_name, val, description=desc))
        elif op_key in ("not", "ne", "not_equals"):
            rules.append(Rule.must_not_equal(field_name, val, description=desc))
        elif op_key in ("in", "allowed", "one_of"):
            rules.append(Rule.allowed(field_name, list(val), description=desc))
        elif op_key in ("not_in", "denied"):
            denied = list(val)
            if not denied:
                raise ValueError(f"not_in for {field_name!r} requires at least one excluded value")
            for idx, item in enumerate(denied):
                rules.append(
                    Rule(
                        desc or f"{field_name} != {item!r}",
                        "ne",
                        field_name,
                        f"__lit_{field_name}_notin_{idx}",
                        _literal=_normalize_kernel_value(item),
                    )
                )
        elif op_key in ("subset", "subset_of", "all_within"):
            rules.append(
                Rule(
                    desc or f"{field_name} subset of {list(val)!r}",
                    "subset",
                    field_name,
                    f"__lit_{field_name}_subset",
                    _literal=list(val),
                )
            )
        elif op_key == "total_max":
            rules.append(Rule.total_max(field_name, val, description=desc))
        elif op_key == "eq_field":
            rules.append(Rule.eq(desc or f"{field_name} == {val}", field_name, str(val)))
        elif op_key == "ne_field":
            rules.append(Rule.ne(desc or f"{field_name} != {val}", field_name, str(val)))
        elif op_key == "le_field":
            rules.append(Rule.le(desc or f"{field_name} <= {val}", field_name, str(val)))
        elif op_key == "lt_field":
            rules.append(Rule.lt(desc or f"{field_name} < {val}", field_name, str(val)))
        elif op_key == "ge_field":
            rules.append(Rule.at_least(desc or f"{field_name} >= {val}", field_name, str(val)))
        elif op_key == "subset_field":
            rules.append(Rule.subset(desc or f"{field_name} subset of {val}", field_name, str(val)))
        else:
            raise ValueError(
                f"Unsupported policy constraint {raw_op!r} for field {field_name!r}. "
                "Use max, min, lt, gt, eq, not, in, not_in, subset_of, total_max, or *_field."
            )
    return rules


def _compile_field_spec(spec: dict[str, Any]) -> list[Rule]:
    """Compile concise dict/tuple/kwarg shorthand into deterministic ``Rule`` objects."""
    rules: list[Rule] = []
    for field_name, cond in spec.items():
        if not isinstance(field_name, str) or not field_name.strip():
            raise ValueError(f"Policy field name must be a non-empty string, got {field_name!r}")
        if isinstance(cond, Rule):
            rules.append(cond)
            continue
        if _is_operator_tuple(cond):
            rules.extend(_compile_op_dict(field_name, {cond[0]: cond[1]}))
            continue
        if isinstance(cond, (list, tuple)):
            rules.append(Rule.allowed(field_name, list(cond)))
            continue
        if isinstance(cond, dict):
            desc = str(cond.get("description") or "")
            ops = {k: v for k, v in cond.items() if k != "description"}
            if not ops:
                raise ValueError(f"Empty constraint dict for field {field_name!r}")
            rules.extend(_compile_op_dict(field_name, ops, desc=desc))
            continue
        rules.append(Rule.must_equal(field_name, cond))
    return rules


def _schema_hints(schema: type[Any]) -> dict[str, Any]:
    """Resolve field annotations from a TypedDict, dataclass, or Pydantic model."""
    try:
        hints = get_type_hints(schema)
    except Exception:
        hints = dict(getattr(schema, "__annotations__", {}) or {})
    if not hints:
        raise TypeError(
            f"policy_for() expected a TypedDict, dataclass, or annotated class with fields, got {schema!r}"
        )
    return hints


def _unwrap_optional(tp: Any) -> Any:
    origin = get_origin(tp)
    if origin in (Union, getattr(types, "UnionType", Union)):
        non_none = [a for a in get_args(tp) if a is not type(None)]
        if len(non_none) == 1:
            return non_none[0]
    return tp


def _describe_field_type(tp: Any) -> tuple[str, tuple[Any, ...] | None]:
    """Classify a Python type annotation into Vitryc's 4 kernel types + optional Literal choices."""
    tp = _unwrap_optional(tp)
    origin = get_origin(tp)
    if origin is Literal:
        choices = get_args(tp)
        if choices and all(isinstance(c, str) for c in choices):
            return "identifier", choices
        if choices and all(type(c) is int for c in choices):
            return "number", choices
        return "any", choices
    if tp is bool:
        return "boolean", None
    if tp is int:
        return "number", None
    if tp is str:
        return "identifier", None
    if origin in (list, tuple):
        args = get_args(tp)
        if args:
            elem_kind, elem_choices = _describe_field_type(args[0])
            if elem_kind == "number":
                return "amounts", elem_choices
            if elem_kind == "identifier":
                return "identifiers", elem_choices
    return "any", None


def _check_literal_choice(field_name: str, val: Any, choices: tuple[Any, ...] | None) -> None:
    if choices is not None and val not in choices:
        raise ValueError(
            f"Invalid value {val!r} for field {field_name!r}; allowed values: {list(choices)!r}"
        )


def _validate_spec_against_schema(schema: type[Any], spec: dict[str, Any]) -> None:
    """Fail-fast validation of field names, Literal values, and operator types against a Python schema."""
    hints = _schema_hints(schema)
    valid_list = ", ".join(sorted(hints))
    for field_name, cond in spec.items():
        if field_name not in hints:
            raise ValueError(
                f"Unknown field {field_name!r} for schema {schema.__name__} (valid fields: {valid_list})"
            )
        kind, choices = _describe_field_type(hints[field_name])
        if isinstance(cond, Rule):
            continue
        if isinstance(cond, (list, tuple)):
            if kind not in ("identifier", "any"):
                raise TypeError(
                    f"Allowlist constraint on {field_name!r} requires a str/Literal field, got {kind}"
                )
            for item in cond:
                if not isinstance(item, str):
                    raise TypeError(f"Allowlist entries for {field_name!r} must be str, got {type(item).__name__}")
                _check_literal_choice(field_name, item, choices)
            continue
        if isinstance(cond, dict):
            for op_key, val in cond.items():
                if op_key == "description":
                    continue
                if op_key in ("max", "min", "lt"):
                    if kind not in ("number", "any"):
                        raise TypeError(
                            f"Numeric operator {op_key!r} is invalid for {field_name!r} (schema type: {kind})"
                        )
                elif op_key == "total_max":
                    if kind not in ("amounts", "any"):
                        raise TypeError(
                            f"'total_max' requires list[int] field, but {field_name!r} is {kind}"
                        )
                elif op_key in ("in", "allowed", "one_of"):
                    if kind not in ("identifier", "any"):
                        raise TypeError(
                            f"Operator {op_key!r} requires str/Literal field, but {field_name!r} is {kind}"
                        )
                    for item in val:
                        _check_literal_choice(field_name, item, choices)
                elif op_key in ("subset", "subset_of", "all_within"):
                    if kind not in ("identifiers", "any"):
                        raise TypeError(
                            f"Operator {op_key!r} requires list[str] field, but {field_name!r} is {kind}"
                        )
                    for item in val:
                        _check_literal_choice(field_name, item, choices)
                elif op_key in ("eq", "equals", "not", "ne", "not_equals"):
                    if kind == "number" and type(val) is not int:
                        raise TypeError(f"Field {field_name!r} expects int, got {type(val).__name__}")
                    if kind == "identifier" and not isinstance(val, str):
                        raise TypeError(f"Field {field_name!r} expects str, got {type(val).__name__}")
                    _check_literal_choice(field_name, val, choices)
                elif op_key.endswith("_field"):
                    target_field = str(val)
                    if target_field not in hints:
                        raise ValueError(
                            f"Unknown comparison field {target_field!r} in {field_name}.{op_key} "
                            f"for schema {schema.__name__} (valid fields: {valid_list})"
                        )
                    target_kind, _ = _describe_field_type(hints[target_field])
                    if kind != "any" and target_kind != "any" and kind != target_kind:
                        raise TypeError(
                            f"Cannot compare {field_name!r} ({kind}) with {target_field!r} ({target_kind})"
                        )
            continue
        if kind == "number" and type(cond) is not int:
            raise TypeError(f"Field {field_name!r} expects int, got {type(cond).__name__}")
        if kind == "identifier" and not isinstance(cond, str):
            raise TypeError(f"Field {field_name!r} expects str, got {type(cond).__name__}")
        _check_literal_choice(field_name, cond, choices)


def policy_for(
    schema: type[Any],
    *,
    description: str = "",
    **field_checks: Any,
) -> Policy:
    """Build a schema-validated ``Policy`` backed by a Python ``TypedDict``, ``@dataclass``, or Pydantic model.

    Catches typos in field names, invalid ``Literal[...]`` values, and numeric/string/list
    operator mismatches immediately at definition time — and keeps validating on ``.override()`` and ``.drop()``.
    """
    if not field_checks:
        raise ValueError("policy_for() requires at least one field check")
    _validate_spec_against_schema(schema, field_checks)
    compiled = _compile_field_spec(field_checks)
    return Policy(*compiled, description=description, schema=schema)


def policy(
    *rules: Rule,
    description: str = "",
    known: dict[str, Any] | None = None,
    **field_checks: Any,
) -> Policy:
    """Dead-simple policy builder accepting kwargs, ``Rule`` objects, or both.

    Examples::

        # Level 1 — 1-line shorthand
        wire = vitryc.policy(
            amount_cents={"max": 500_000},
            kyc_status="verified",
            currency=["USD", "EUR"],
        )

        # Level 2 — combine shorthand + custom Rule + overrides
        vip_wire = wire.override(amount_cents={"max": 2_500_000})
    """
    compiled: list[Rule] = []
    for item in rules:
        if isinstance(item, Mapping):
            compiled.extend(_compile_field_spec(dict(item)))
        else:
            compiled.append(item)
    if field_checks:
        compiled.extend(_compile_field_spec(field_checks))
    return Policy(*compiled, known=known, description=description)


class _PolicyPresets:
    """Ready-to-use starter policies with 1-line kwarg overrides for common agent actions."""

    @staticmethod
    def payments(
        *,
        max_amount_cents: int = 500_000,
        currencies: list[str] | tuple[str, ...] = ("USD", "EUR"),
        require_kyc: bool = True,
        max_daily_cents: int | None = None,
        description: str = "Payment / wire release guard",
        **overrides: Any,
    ) -> Policy:
        spec: dict[str, Any] = {
            "amount_cents": {"max": max_amount_cents, "description": f"Amount <= {max_amount_cents} cents"},
            "currency": {"in": list(currencies), "description": f"Currency in {list(currencies)}"},
        }
        if require_kyc:
            spec["kyc_status"] = {"eq": "verified", "description": "Account KYC verified"}
        if max_daily_cents is not None:
            spec["daily_wires"] = {
                "total_max": max_daily_cents,
                "description": f"Daily total <= {max_daily_cents} cents",
            }
        spec.update(overrides)
        return Policy.from_spec(spec, description=description)

    @staticmethod
    def deploy(
        *,
        max_error_rate_bps: int = 10,
        min_sample_requests: int = 1_000,
        max_traffic_pct: int = 25,
        require_global_telemetry: bool = True,
        allowed_envs: list[str] | tuple[str, ...] = ("staging", "canary", "prod"),
        description: str = "Canary & production rollout guard",
        **overrides: Any,
    ) -> Policy:
        spec: dict[str, Any] = {
            "error_rate_bps": {"max": max_error_rate_bps, "description": f"Error rate <= {max_error_rate_bps} bps"},
            "sample_requests": {"min": min_sample_requests, "description": f"At least {min_sample_requests} requests"},
            "step_traffic_pct": {"max": max_traffic_pct, "description": f"Traffic step <= {max_traffic_pct}%"},
            "target_env": {"in": list(allowed_envs), "description": f"Environment in {list(allowed_envs)}"},
        }
        if require_global_telemetry:
            spec["telemetry_scope"] = {"eq": "global", "description": "Global telemetry required"}
        spec.update(overrides)
        return Policy.from_spec(spec, description=description)

    @staticmethod
    def iac(
        *,
        allow_destructive: bool = False,
        max_resources_changed: int = 15,
        require_private_db: bool = True,
        require_hosted_auth: bool = True,
        allowed_envs: list[str] | tuple[str, ...] = ("staging", "production"),
        description: str = "OpenTofu / Terraform deployment guard",
        **overrides: Any,
    ) -> Policy:
        spec: dict[str, Any] = {
            "resources_changed": {"max": max_resources_changed, "description": f"Blast radius <= {max_resources_changed} resources"},
            "environment": {"in": list(allowed_envs), "description": f"Environment in {list(allowed_envs)}"},
        }
        if not allow_destructive:
            spec["destructive_changes"] = {"eq": 0, "description": "Zero destructive delete/replace actions"}
        if require_private_db:
            spec["public_db_exposed"] = {"eq": "no", "description": "Database stays private"}
        if require_hosted_auth:
            spec["local_auth_disabled"] = {"eq": "yes", "description": "Hosted auth enforces VITRYC_LOCAL_MODE=0"}
        spec.update(overrides)
        return Policy.from_spec(spec, description=description)

    @staticmethod
    def refund(
        *,
        max_daily_cents: int = 100_000,
        require_within_charge: bool = True,
        description: str = "Customer refund guard",
        **overrides: Any,
    ) -> Policy:
        spec: dict[str, Any] = {
            "daily_refunds": {"total_max": max_daily_cents, "description": f"Daily refunds <= {max_daily_cents} cents"},
        }
        if require_within_charge:
            spec["refund_cents"] = {"le_field": "charged_cents", "description": "Refund stays within original charge"}
        spec.update(overrides)
        return Policy.from_spec(spec, description=description)


policies = _PolicyPresets()


class Contract:
    """Fluent builder for declarative multi-step business-rule contracts.

    Example:
        spec = (
            Contract("wire-v1", description="Approve treasury wire within daily limit.")
            .policy("limit", Policy(Rule.le("Within daily limit", "amount_cents", "daily_limit"), known={"daily_limit": 500000}))
            .policy("ok", Policy(Rule.eq("Dual approval", "approved", "required"), known={"required": "yes"}))
            .step("screen", agent="Sanctions", policy="ok")
            .step("limit", agent="Treasury", policy="limit", requires=["screen"])
            .step("release", agent="WireOps", policy="ok", requires=["limit"])
            .target("release")
            .build()
        )
    """

    def __init__(self, contract_id: str, *, description: str) -> None:
        self.id = contract_id
        self.description = description
        self._policies: dict[str, dict[str, Any]] = {}
        self._requirements: dict[str, dict[str, Any]] = {}
        self._target: str | None = None

    def policy(self, name: str, policy: Policy) -> Contract:
        self._policies[name] = policy.to_dict()
        return self

    def step(
        self,
        step_id: str,
        *,
        agent: str,
        policy: str,
        requires: list[str] | tuple[str, ...] = (),
    ) -> Contract:
        self._requirements[step_id] = {
            "agent": agent,
            "policy": policy,
            "requires": list(requires),
        }
        return self

    def target(self, step_id: str) -> Contract:
        self._target = step_id
        return self

    def build(self) -> dict[str, Any]:
        """Validate DAG + rules through Vitryc's strict registry checker and return spec dict."""
        if self._target is None:
            raise ValueError(f"Contract {self.id!r} must specify .target(step_id)")
        spec = {
            "description": self.description,
            "target": self._target,
            "policies": dict(self._policies),
            "requirements": dict(self._requirements),
        }
        _contracts._check_registry({self.id: spec})
        return spec

    def to_registry(self) -> dict[str, dict[str, Any]]:
        return {self.id: self.build()}


@dataclass(frozen=True)
class Intervention:
    """Explicit, honest intervention descriptor across frontier and open-weight depths.

    - Frontier + Open Weights: ``tool``, ``prompt``, ``model``, ``token``
    - Open Weights only (``src/neural/``): ``logit``, ``activation``, ``weight``
    """

    target: InterventionTarget
    span: str | int
    payload: dict[str, Any]

    @property
    def requires_open_weights(self) -> bool:
        return self.target in OPEN_WEIGHT_ONLY_TARGETS

    def validate_for_provider(self, provider: str) -> None:
        if self.requires_open_weights and provider not in OPEN_WEIGHT_PROVIDERS:
            raise ValueError(
                f"Cannot apply '{self.target}' intervention on closed frontier provider '{provider}'. "
                "Logit, activation, and weight interventions require open-weight checkpoints "
                "(huggingface, qwen, ollama, vllm)."
            )

    def to_override(self) -> dict[str | int, dict[str, Any]]:
        """Convert to the exact ``overrides`` mapping accepted by ``vitryc.fork_run()``."""
        if self.requires_open_weights:
            return {self.span: {"neural_intervention": {"target": self.target, **self.payload}}}
        return {self.span: dict(self.payload)}

    @classmethod
    def tool(cls, span: str | int, *, output: Any) -> Intervention:
        return cls("tool", span, {"output": output})

    @classmethod
    def prompt(
        cls,
        span: str | int,
        *,
        system: str | None = None,
        context: Any = None,
    ) -> Intervention:
        patch: dict[str, Any] = {}
        if system is not None:
            patch["kwargs"] = {"system": system}
        if context is not None:
            patch["context"] = context
        return cls("prompt", span, patch)

    @classmethod
    def model(cls, span: str | int, *, model: str, provider: str | None = None) -> Intervention:
        patch: dict[str, Any] = {"model": model}
        if provider is not None:
            patch["provider"] = provider
        return cls("model", span, patch)

    @classmethod
    def token(
        cls,
        span: str | int,
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> Intervention:
        kwargs: dict[str, Any] = {}
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if temperature is not None:
            kwargs["temperature"] = temperature
        return cls("token", span, {"kwargs": kwargs})

    @classmethod
    def logit(cls, span: str | int, *, token_id: int, delta: float) -> Intervention:
        return cls("logit", span, {"token_id": token_id, "delta": delta})

    @classmethod
    def activation(
        cls,
        span: str | int,
        *,
        layers: tuple[int, int] | list[int],
        scale: float = 1.0,
    ) -> Intervention:
        return cls("activation", span, {"layers": list(layers), "scale": scale})

    @classmethod
    def weight(cls, span: str | int, *, adapter: str, scale: float = 1.0) -> Intervention:
        return cls("weight", span, {"adapter": adapter, "scale": scale})
