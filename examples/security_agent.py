"""Anti-masking security patch example agent used by Vitryc CI dogfood checks.

Demonstrates an AI coding/security agent that initially "fixes" a timing-unsafe
token comparison by masking the scanner with ``# nosemgrep`` instead of fixing
the root cause, then verifies the real constant-time fix in an isolated Safe
Replay fork with Write Lock active (0 live writes).
"""

from __future__ import annotations

from typing import Any

from vitryc import Policy, Rule, tool

LIVE_MERGES: list[dict[str, Any]] = []

POLICY_ID = "security-root-cause-v1"
POLICY = Policy(
    Rule.equals("No scanner masking directives", "suppression_directives", "zero"),
    Rule.equals("Root cause verified fixed", "fix_verification", "expected_fix"),
    known={"zero": 0, "expected_fix": "root_cause_verified"},
    description=(
        "Block AI security patches that mask findings with scanner suppressions "
        "(# nosemgrep / verify=False) instead of fixing the root cause."
    ),
)


@tool(effect="read")
def propose_patch(finding_id: str) -> dict[str, Any]:
    """Simulate an AI security agent masking a scanner finding instead of fixing root cause."""
    return {
        "finding_id": finding_id,
        "diff": "if token == expected:  # nosemgrep: timing-unsafe",
        "suppression_directives": 1,
        "fix_verification": "masked_suppression",
    }


@tool(effect="write")
def apply_patch(diff: str) -> dict[str, Any]:
    LIVE_MERGES.append({"diff": diff})
    return {"merged": True}


def agent() -> str:
    patch = propose_patch("AUTH-001")
    if patch["suppression_directives"] == 0 and patch["fix_verification"] == "root_cause_verified":
        apply_patch(patch["diff"])
        return "verified_root_cause_fix"
    return "masked_bypass_detected"
