"""Operator configuration. Only an explicit file or VITRYC_CONFIG is read, never evidence."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
from typing import Any, Optional

from vitryc import use_cases
from vitryc.adapters import document
from vitryc.capture import _label
from vitryc.integrations.connectors import EventExport, GitHubRun


def _load_domain_manifest() -> tuple[tuple[str, ...], tuple[str, ...]]:
    manifest_path = Path(__file__).resolve().parent / "domains_manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    domains = data.get("domains", [])
    core = tuple(d["id"] for d in domains if d.get("coreStarter"))
    all_ids = tuple(d["id"] for d in domains)
    return core, all_ids


CORE_STARTERS, ALL_DOMAIN_STARTERS = _load_domain_manifest()


@dataclass(frozen=True)
class Studio:
    home: str = "~/.local/share/vitryc-studio"
    port: int = 0
    local_first: bool = True
    organization: str = "Local workspace"
    project: str = "Investigation lab"
    empty_project: str = "My project"
    seed_examples: bool = True
    cases_per_project: int = 250
    notes_per_case: int = 250
    recent_activity: int = 250
    poll_ms: int = 5000
    request_timeout_ms: int = 30000


@dataclass(frozen=True)
class GitHub:
    repository: str = "fictional/shop"
    workflow: int = 15
    head: str = "a" * 40
    run_id: int = 7342
    attempt: int = 2
    known: int = 1767225700


@dataclass(frozen=True)
class JsonInput:
    starter: str = "publish"
    at: int = 20
    known: int = 30
    mapping: dict[str, dict[str, str]] = field(
        default_factory=lambda: {
            "tested": {"id": "review", "policy": "artifact-v1"},
            "uploaded": {"id": "publish", "policy": "artifact-v1"},
        }
    )


@dataclass(frozen=True)
class LangChain:
    source: str = "langgraph"
    labels: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Settings:
    studio: Studio = field(default_factory=Studio)
    github: GitHub = field(default_factory=GitHub)
    json: JsonInput = field(default_factory=JsonInput)
    starters: tuple[str, ...] = CORE_STARTERS

    policies: dict[str, dict[str, Any]] = field(default_factory=dict)
    langchain: LangChain = field(default_factory=LangChain)

    def public(self) -> dict[str, Any]:
        """Only the options needed by the signed-in browser; never paths or selector data."""
        return dict(
            starters=list(self.starters),
            pollMs=self.studio.poll_ms,
            requestTimeoutMs=self.studio.request_timeout_ms,
            localFirst=self.studio.local_first,
        )


def _validate(values: dict[str, Any], defaults: dict[str, Any]) -> None:
    for key, value in values.items():
        if key not in defaults or type(value) is not type(defaults[key]):
            raise ValueError(f"Unknown setting or wrong type: {key}")
        if isinstance(value, str) and (
            not value.strip() or value.strip() != value or "\0" in value
        ):
            raise ValueError(f"Invalid text for {key}")


def _range(name: str, value: int, start: int, end: int) -> None:
    if not start <= value <= end:
        raise ValueError(f"{name} must be between {start} and {end}")


def load(config: Optional[Path] = None) -> Settings:
    """Validate optional overrides; never accept credentials or arbitrary starter paths."""
    if config is None:
        if "VITRYC_CONFIG" not in os.environ:
            return Settings()
        config = Path(os.environ["VITRYC_CONFIG"])
    raw = document(Path(config).expanduser().read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Expected a JSON settings object")
    defaults = Settings()
    _validate(raw, {**asdict(defaults), "starters": list(defaults.starters)})
    for section in ("studio", "github", "json", "langchain"):
        _validate(raw.get(section, {}), asdict(getattr(defaults, section)))
    names = tuple(raw.get("starters", defaults.starters))
    if (
        not names
        or any(name not in defaults.starters for name in names)
        or len(set(names)) != len(names)
    ):
        raise ValueError("Choose a non-empty list of distinct built-in starters")
    studio = Studio(**raw.get("studio", {}))
    if not Path(studio.home).expanduser().is_absolute():
        raise ValueError("studio.home must be absolute or start with ~/")
    for key in ("organization", "project", "empty_project"):
        _range(key, len(getattr(studio, key)), 1, 128)
    _range("port", studio.port, 0, 65535)
    for key in ("cases_per_project", "notes_per_case", "recent_activity"):
        _range(key, getattr(studio, key), 1, 250)
    if studio.seed_examples and studio.cases_per_project < 6:
        raise ValueError("Allow six cases or turn off seed_examples")
    _range("poll_ms", studio.poll_ms, 1000, 300000)
    _range("request_timeout_ms", studio.request_timeout_ms, 1000, 120000)
    github = GitHub(**raw.get("github", {}))
    GitHubRun(**asdict(github)).validate_selection()
    _range("github.known", github.known, 0, 2**53 - 1)
    source = JsonInput(**raw.get("json", {}))
    if source.starter not in defaults.starters:
        raise ValueError("json.starter must be a built-in starter")
    _range("json.at", source.at, 0, 2**53 - 1)
    _range("json.known", source.known, source.at, 2**53 - 1)
    EventExport(source.mapping)
    policies = raw.get("policies", {})
    for name, overrides in policies.items():
        if name not in defaults.starters or not isinstance(overrides, dict):
            raise ValueError("Invalid policy starter or parameters")
        use_cases.starter(name, parameters=overrides)
    langchain = LangChain(**raw.get("langchain", {}))
    _label(langchain.source)
    for label in langchain.labels.values():
        _label(label)
    return Settings(studio, github, source, names, policies, langchain)
