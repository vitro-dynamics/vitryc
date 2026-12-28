"""Public local client. No provider calls, implicit saves, or process-global project changes."""

from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
from typing import Iterator, Optional, Union, cast

from vitryc import types as t
from vitryc.playback import Packet, _make as _make_playback
from vitryc.sdk.tasks import Tasks
from vitryc.integrations.connectors import EvidenceAdapter
from vitryc.journal import archive, history
from vitryc.journal.archive import open_project as open_project
from vitryc.rules import contracts, gate, investigation
from vitryc import use_cases, workspace
from ..adapters import _int, _id


def initialize(directory: t.PathInput, *, use_case: t.PathInput = "publish") -> dict[str, str]:
    """Create a new self-contained example without replacing an existing project."""
    root = Path(directory)
    key, starter = use_cases.starter(use_case)
    with workspace.new_project(root):
        for name, filename in (("contracts", ".contracts.pending"), ("trace", "trace.json")):
            with (root / filename).open("x", encoding="utf-8") as stream:
                json.dump(starter[name], stream, indent=2)
                stream.write("\n")
    return {"project": str(root), "contract": key, "trace": str(root / "trace.json")}


def ingest_trace(trace: t.Document, contract: str, expected_version: int) -> t.SavedRun:
    """Shared write boundary: normalize the full trace and check the version inside SQLite."""
    _int(expected_version)
    return archive.save(contracts.bind(trace, contract), expected_version=expected_version)


class Vitryc:
    """One project, one pinned contract registry, one optional local journal.

    Findings are JSON-compatible. Adapters are local Python objects,
    never module names or executable instructions from untrusted input.
    """

    def __init__(self, project: Optional[t.PathInput] = None) -> None:
        self._workspace = open_project(project)

    @classmethod
    def init(cls, directory: t.PathInput, *, use_case: t.PathInput = "publish") -> Vitryc:
        """Create a new project and return its client. Existing directories are refused."""
        initialize(directory, use_case=use_case)
        return cls(directory)

    @classmethod
    def starter(
        cls, use_case: t.PathInput = "refund-dispute", *, parameters: Optional[t.Document] = None
    ) -> tuple[Vitryc, str, t.Document]:
        """Return a journal-free client, contract ID and fresh trace. Use only trusted starters."""
        key, data = use_cases.starter(use_case, parameters=parameters)
        client = cls()
        client._workspace = workspace.Workspace(data["contracts"], None, journal_enabled=False)
        return client, key, data["trace"]

    @contextmanager
    def concurrent_journal(self) -> Iterator[Vitryc]:
        """Local-disk WAL lifetime, explicitly owned by this host, not a new project."""
        with workspace.using(self._workspace), archive.concurrent():
            yield self

    @property
    def tasks(self) -> Tasks:
        return Tasks(self._workspace)

    def contracts(self) -> list[t.Document]:
        with workspace.using(self._workspace):
            return contracts.catalog()

    def contract_pin(self, contract: str) -> str:
        """Digest of the operator-selected definition. Retain it outside the evidence stream."""
        with workspace.using(self._workspace):
            return gate.contract_pin(contract)

    def gate(
        self,
        payload: t.Document,
        *,
        contract: str,
        pin: str,
        run: str,
        at: int,
        known: int,
        trace_pin: Optional[str] = None,
        adapter: Optional[EvidenceAdapter] = None,
    ) -> gate.Receipt:
        """Check raw evidence or a trusted adapter output. Never accept embedded rules."""
        trace = payload if adapter is None else adapter.normalize(payload)
        with workspace.using(self._workspace):
            return gate.decide(
                trace,
                contract=contract,
                pin=pin,
                run=run,
                at=at,
                known=known,
                trace_pin=trace_pin,
            )

    def signed_gate(
        self,
        *,
        request: t.Document,
        sources: t.Sources,
        allowed_signers: t.PathInput,
        max_age: int,
        now: Optional[int] = None,
    ) -> t.SignedGate:
        """Verify separately signed source prefixes and evaluate the scoped contract."""
        from vitryc.authorization import coverage

        with workspace.using(self._workspace):
            return coverage.decide(
                request=request,
                sources=sources,
                allowed_signers=allowed_signers,
                max_age=max_age,
                now=now,
            )

    def consume_signed(
        self,
        *,
        request: t.Document,
        sources: t.Sources,
        allowed_signers: t.PathInput,
        max_age: int,
        witness: str,
        witness_signature: t.PathInput,
        match_contents: bool = False,
    ) -> t.ConsumedGate:
        """Verify an independent scope signature and atomically consume a challenge."""
        from vitryc.authorization import once

        with workspace.using(self._workspace):
            return once.consume(
                request=request,
                sources=sources,
                allowed_signers=allowed_signers,
                max_age=max_age,
                witness=witness,
                witness_signature=witness_signature,
                match_contents=match_contents,
            )

    def signed_record(self, run: str, *, version: Optional[int] = None) -> t.Document:
        """Retrieve historical witnessed checks, not a fresh decision."""
        from vitryc.authorization import once

        with workspace.using(self._workspace):
            return once.lookup(run, version=version)

    def normalize(
        self, payload: t.Document, *, contract: str, adapter: Optional[EvidenceAdapter] = None
    ) -> t.Document:
        """Build a policy-bound history graph, not a minimal gate input. Does not save."""
        trace = payload if adapter is None else adapter.normalize(payload)
        with workspace.using(self._workspace):
            return history.validate(contracts.bind(trace, contract))

    def verify(
        self,
        payload: t.Document,
        *,
        contract: str,
        at: int,
        known: int,
        adapter: Optional[EvidenceAdapter] = None,
    ) -> t.Finding:
        """Check the selected root claim at two inclusive cutoffs. Never saves."""
        trace = payload if adapter is None else adapter.normalize(payload)
        with workspace.using(self._workspace):
            return contracts.claim(trace, contract, at, known)

    def suggest(
        self,
        payload: t.Document,
        *,
        contract: str,
        at: int,
        known: int,
        offers: list[t.Document],
        objective: t.Objective = "cost",
        exact: bool = False,
    ) -> t.Document:
        graph = self.normalize(payload, contract=contract)
        with workspace.using(self._workspace):
            return investigation.suggest(
                graph, graph["root"], at, known, offers, objective, exact=exact
            )

    def ingest(
        self,
        payload: t.Document,
        *,
        contract: str,
        expected_version: int,
        adapter: Optional[EvidenceAdapter] = None,
    ) -> t.SavedRun:
        """Save a full contract-bound trace. Use zero for a new run; then the last version."""
        trace = payload if adapter is None else adapter.normalize(payload)
        with workspace.using(self._workspace):
            return ingest_trace(trace, contract, expected_version)

    def ingest_batch(
        self,
        updates: Union[list[tuple[t.Document, int]], tuple[tuple[t.Document, int], ...]],
        *,
        contract: str,
        adapter: Optional[EvidenceAdapter] = None,
    ) -> list[t.SavedRun]:
        """Commit 1–64 distinct runs atomically. Each entry is (payload, expected_version)."""
        if not isinstance(updates, (list, tuple)) or not 1 <= len(updates) <= 64:
            raise ValueError("Supply 1–64 updates")
        records = []
        seen = set()
        with workspace.using(self._workspace):
            for entry in updates:
                if not isinstance(entry, (tuple, list)) or len(entry) != 2:
                    raise ValueError("Expected (payload, expected_version)")
                payload, version = entry
                _int(version)
                trace = payload if adapter is None else adapter.normalize(payload)
                graph = contracts.bind(trace, contract)
                run = _id(graph["run"])
                if run in seen:
                    raise ValueError("Use distinct run IDs in a single batch")
                seen.add(run)
                records.append((deepcopy(graph), version))
            return archive.save_many(records)

    def save_runtime(self, trace: t.Document, *, expected_version: int) -> t.SavedRun:
        """Append a Vitryc observation prefix in this project, never dispatch tools."""
        from vitryc.observation.runtime_journal import save

        with workspace.using(self._workspace):
            return save(trace, expected_version=expected_version)

    def load_runtime(
        self, run: str, *, version: int, checkpoint: Optional[str] = None
    ) -> t.Document:
        """Recover a versioned runtime trace, optionally checking an independent pin."""
        from vitryc.observation.runtime_journal import load

        with workspace.using(self._workspace):
            return load(run, version, checkpoint=checkpoint)

    def check_continuity(self, previous: t.PathInput, *, journal_pin: str) -> t.Document:
        """Check retention against an earlier independently pinned snapshot or project."""
        from vitryc.journal.operations import continuity

        with workspace.using(self._workspace):
            return continuity(previous, journal_pin=journal_pin)

    def check_journal(self, *, journal_pin: Optional[str] = None) -> t.Journal:
        """Validate and fingerprint this project; a pin mismatch raises, never refreshes."""
        from vitryc.journal.operations import check_journal

        with workspace.using(self._workspace):
            archive.require_current()
            result = check_journal(deep=True)
            if journal_pin is not None and result["journal_pin"] != journal_pin:
                raise ValueError("Journal pin mismatch")
            return result

    def runs(self) -> list[t.Run]:
        with workspace.using(self._workspace):
            return archive.catalog()

    def playback(
        self,
        run: str,
        *,
        source: Union[t.Document, int],
        contract: str,
        pin: str,
        at: int,
        known: int,
    ) -> Packet:
        """Freeze one action's knowledge timeline from a minimal trace or saved version.

        Contains visible facts, including superseded evidence. Keep private.
        The approved contract pin must be supplied separately from the source.
        """
        if type(pin) is not str or pin != self.contract_pin(contract):
            raise ValueError("Unexpected contract pin")
        with workspace.using(self._workspace):
            version = None
            if isinstance(source, int):
                if type(source) is not int or not 1 <= source < 2**63:
                    raise ValueError("Expected a positive journal version")
                version = source
                graph = self._load(run, version)
            else:
                if not isinstance(source, dict) or set(source) != {"run", "model", "events"}:
                    raise ValueError("Supply only a minimal trace or a saved version")
                graph = self.normalize(deepcopy(source), contract=contract)
            return _make_playback(
                graph,
                run=run,
                contract=contract,
                description=contracts.get(contract)["description"],
                pin=pin,
                at=at,
                known=known,
                version=version,
            )

    def replay(self, run: str, *, version: int, at: int, known: int) -> t.Finding:
        with workspace.using(self._workspace):
            graph = self._load(run, version)
            return cast(t.Finding, history.snapshot(graph, graph["root"], at, known))

    def compare(self, run: str, *, version: int, at: int, before: int, after: int) -> t.Change:
        with workspace.using(self._workspace):
            graph = self._load(run, version)
            return history.compare(graph, graph["root"], at, before, after)

    @staticmethod
    def _load(run: str, version: int) -> t.Document:
        graph = archive.load(_id(run), _int(version))
        if graph["engine"] != "contract-v1":
            raise ValueError("Legacy graph: use the history command with an explicit target")
        return graph
