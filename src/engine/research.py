"""Research-backed counterfactual auditing & attribution primitives.

For everyday development, use the plain-English ``vitryc.check()`` front door.
Import directly from ``vitryc.research`` when you need raw Walsh/Banzhaf fits,
custom ranked-context protocols, ToolRobustBench fault plans, or causal bisect.
"""

from vitryc.execution import compare_runs
from vitryc.sdk.attribution import attribute_action, decompose_span_atoms, walsh_banzhaf_degree2
from vitryc.sdk.evidence_audit import (
    MirroredEvidencePair,
    audit,
    build_audit_report,
    invariance_audit,
    mirrored_evidence_audit,
    ranked_context_audit,
    tool_robustness_audit,
)
from vitryc.sdk.localization import causal_bisect

__all__ = [
    "audit",
    "attribute_action",
    "build_audit_report",
    "causal_bisect",
    "compare_runs",
    "decompose_span_atoms",
    "invariance_audit",
    "MirroredEvidencePair",
    "mirrored_evidence_audit",
    "ranked_context_audit",
    "tool_robustness_audit",
    "walsh_banzhaf_degree2",
]
