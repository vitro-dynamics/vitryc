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


class ReviewDirectory:
    """A private operator-owned tree. No file names or evidence come from the browser."""

    def __init__(self, root: Path, signers: Path | None = None):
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
        return cls(Path(root), Path(signers) if signers else None) if root else None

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
            if self.signers:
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
            fact = None
            if result["binding"] == "eligible" and result["reason"] != "missing_field":
                fact = json.dumps(document(raw.decode("utf8"))["fields"][request["field"]])
            return dict(
                state="recomputed",
                claim=json.dumps(request["claim"]),
                fact=fact,
                source=request["expected"]["source"],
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
