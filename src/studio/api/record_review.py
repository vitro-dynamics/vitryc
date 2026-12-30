"""Recompute a host-provisioned review for one complete, original recording."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re

from vitryc.adapters import document
from vitryc.execution import RunRecord
from vitryc.sdk import claims
from vitryc.sdk.differential import measured
from vitryc.sdk.prevention import assess_prevention


def _panel(directory: Path) -> dict:
    # A host-provided historical comparison, never supplied by the recording.
    def load(name):
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Invalid panel file")
        with path.open("rb") as handle:
            raw = handle.read(8 * claims.LIMIT + 1)
        if len(raw) > 8 * claims.LIMIT:
            raise ValueError("Panel file exceeds 8 MiB")
        return document(raw.decode("utf8"))

    plan, rows = load("plan.json"), load("trials.json")
    assessment = assess_prevention(plan, rows)
    return {
        row["run_id"]: (
            row["receipt"],
            dict(
                status=assessment["status"],
                case=row["case"],
                arm=row["arm"],
                change=plan["change"],
                cases=len(plan["cases"]),
                trials=len(rows),
            ),
        )
        for row in rows
    }


class ReviewDirectory:
    """A private operator-owned tree. No file names or evidence come from the browser."""

    def __init__(
        self,
        root: Path,
        signers: Path | None = None,
        witness: str | None = None,
        panel: Path | None = None,
    ):
        if signers is not None and panel is not None:
            raise ValueError("A trusted-local panel cannot replace a signed review")
        self.panel = _panel(panel) if panel else {}
        if witness is not None and (not witness.strip() or signers is None):
            raise ValueError("A witness requires a principal and allowed signers")
        self.witness = witness
        self.root = root.resolve(strict=True)
        self.signers = signers.resolve(strict=True) if signers is not None else None
        if not self.root.is_dir() or (self.signers is not None and not self.signers.is_file()):
            raise ValueError("Invalid review directory or signer configuration")

    @classmethod
    def configured(cls) -> ReviewDirectory | None:
        root = os.getenv("VITRYC_REVIEW_DIR")
        signers = os.getenv("VITRYC_REVIEW_SIGNERS")
        if signers is not None and (not root or not signers):
            raise ValueError("Configure both the review directory and allowed signers")
        witness = os.getenv("VITRYC_REVIEW_WITNESS")
        panel = os.getenv("VITRYC_REVIEW_PANEL")
        if panel is not None and not panel.strip():
            raise ValueError("Expected a non-empty review panel directory")
        if (witness is not None or panel is not None) and not root:
            raise ValueError("A witness or panel requires a configured review directory")
        return (
            cls(
                Path(root),
                Path(signers) if signers else None,
                witness,
                Path(panel) if panel else None,
            )
            if root
            else None
        )

    def lookup(self, run: RunRecord) -> dict | None:
        if run.mode != "recorded" or run.parent_run_id or not re.fullmatch("[0-9a-f]{32}", run.id):
            return None
        folder = self.root / run.id
        try:
            if folder.is_symlink():
                raise ValueError("Expected private run directory")
            if not folder.exists():
                return None
            if not measured(run) or type(run.decision) is not str:
                raise ValueError("Not a complete decision")

            def file(name):
                path = folder / name
                if path.is_symlink() or not path.is_file() or path.stat().st_size > claims.LIMIT:
                    raise ValueError("Invalid review file")
                return path

            def read(name):
                with file(name).open("rb") as f:
                    raw = f.read(claims.LIMIT + 1)
                if len(raw) > claims.LIMIT:
                    raise ValueError("Oversized review file")
                return raw

            request = document(read("request.json").decode("utf8"))
            if (
                not isinstance(request, dict)
                or not isinstance(request.get("expected"), dict)
                or request["expected"].get("subject") != run.id
                or request.get("proposal") != run.decision
            ):
                raise ValueError("Recording mismatch")
            raw = read("snapshot.json")
            saved = read("review.json")
            if self.witness:
                result = claims.review_corroborated(
                    request,
                    raw,
                    signature=file("snapshot.json.sig"),
                    witness_source=self.witness,
                    witness=read("witness.json"),
                    witness_signature=file("witness.json.sig"),
                    allowed_signers=self.signers,
                    check=saved,
                )
            elif self.signers:
                result = claims.review_signed(
                    request,
                    raw,
                    signature=file("snapshot.json.sig"),
                    allowed_signers=self.signers,
                    check=saved,
                )
            else:
                result = claims.review_claim(request, document(raw.decode("utf8")), check=saved)
            # Show only the reviewed operands, never other fields. Preserve large integers.
            fields = document(raw.decode("utf8"))["fields"]
            fact = None
            if result["reference"] != claims.UNKNOWN:
                fact = json.dumps(fields[request["field"]])
            coverage = None
            if (
                result["origin"] == "trusted-local"
                and request["field"] == "successful_events"
                and request["expected"]["source"].endswith(":push+pull_request")
            ):
                if result["binding"] == "eligible" and fields.get("coverage") in (
                    "complete",
                    "unresolved_run",
                ):
                    coverage = fields["coverage"]
                elif result["binding"] == "unavailable" and len(run.spans) == 1:
                    # Trace-only diagnostics: never a reviewed fact or evidence of completeness.
                    span = run.spans[0]
                    if (
                        span.name == "GitHub Actions observation"
                        and span.effect == "read"
                        and isinstance(span.output, dict)
                        and span.output.get("coverage")
                        in (
                            "incomplete_listing",
                            "missing_run",
                            "ambiguous_runs",
                            "identity_mismatch",
                        )
                    ):
                        coverage = span.output["coverage"]
            prevention = None
            if run.id in self.panel:
                receipt, prevention = self.panel[run.id]
                if result != receipt:
                    raise ValueError("Recording no longer matches the tested panel")
            return dict(
                state="recomputed",
                prevention=prevention,
                claim=json.dumps(request["claim"]),
                fact=fact,
                source=request["expected"]["source"],
                witness=result.get("witness_source"),
                corroboration=result.get("corroboration"),
                revision=request["expected"]["revision"],
                coverage=coverage,
                field=request["field"],
                op=request["op"],
                origin=result["origin"],
                reason=result["reason"],
                reference=result["reference"],
                verdict=result["verdict"],
                at=str(result["at"]),
                known=str(result["known"]),
                canonical=json.dumps(
                    result, sort_keys=True, ensure_ascii=True, separators=(",", ":")
                ),
            )
        except (OSError, ValueError, RecursionError):
            # Never return a stale receipt, file content, or provider error to Studio.
            return {"state": "invalid"}
