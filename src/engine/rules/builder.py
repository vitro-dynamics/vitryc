"""Fluent, composable SDK builders for Vitryc business rules, contracts, and interventions.

Compiles directly to Vitryc's declarative ``contract-v1`` format and validates every
policy, dependency graph, and provider intervention boundary eagerly at build time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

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
        """Simple inline equality: ``field_name == value``."""
        return cls(
            description or f"{field_name} == {value!r}",
            "eq",
            field_name,
            f"__lit_{field_name}_eq",
            _literal=value,
        )

    @classmethod
    def must_not_equal(cls, field_name: str, value: Any, *, description: str = "") -> Rule:
        """Simple inline inequality: ``field_name != value``."""
        return cls(
            description or f"{field_name} != {value!r}",
            "ne",
            field_name,
            f"__lit_{field_name}_ne",
            _literal=value,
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

    def __init__(
        self,
        *rules: Rule,
        known: dict[str, Any] | None = None,
        description: str = "",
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

    def referenced_fields(self) -> set[str]:
        """Return every fact field name referenced by this policy's rules."""
        return {r.left for r in self.rules} | {r.right for r in self.rules}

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
            scoped = dict(evidence)
        else:
            ref = self.referenced_fields()
            scoped = {k: v for k, v in evidence.items() if k in ref}
        return _evaluate_policy([r.to_list() for r in self.rules], {**self.known, **scoped})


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
