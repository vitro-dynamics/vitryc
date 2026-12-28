"""An exact UTF-8 agent response and a separately recomputable, scoped companion."""

from hashlib import sha256
import json
from pathlib import Path

from vitryc.authorization import guard, lifecycle
from vitryc.adapters import _fields, document

RULE = "simulated-refund-integrity-v1"
SUCCESS = "authorized_simulated_success"
ONCE = "unique_authorized_simulated_success"
LABELS = {"established", "refuted", "unknown", "inconsistent", "not_applicable"}


def conjunction(terms):
    """Meet of independent yes/no/unknown facts; never approve an empty contract."""
    present = set(terms)
    if present - LABELS:
        raise ValueError("Unknown integrity state")
    present.discard("not_applicable")
    for label in ("inconsistent", "refuted", "unknown", "established"):
        if label in present:
            return label
    return "not_applicable"


def _label(value):
    return {True: "established", False: "refuted", None: "unknown"}[value]


def _derive(raw, view):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 65536:
        raise ValueError("Use 1–65536 UTF-8 response bytes")
    text = raw.decode("utf-8")
    obj = document(text)
    _fields(obj, "decision_id", "action", "claim")
    if obj["decision_id"] != view["decision_id"]:
        raise ValueError("Response belongs to a different decision")
    if obj["claim"] not in (SUCCESS, ONCE):
        raise ValueError("Unsupported claim: use a simulated refund claim")
    action = guard._request(obj["action"])
    final = view["frames"][-1]
    terms = {
        "matches_request": _label(action == view["request"]),
        "original_permit": _label(view["decision"] == "permit"),
        "identity_and_approval": final["authorization"],
        "simulated_execution": _label(True if final["execution"] == "simulated" else None),
        "processor_success": _label(
            {"success": True, "failure": False, "unknown": None}[final["outcome"]]
        ),
        "unique_destination_effect": "unknown" if obj["claim"] == ONCE else "not_applicable",
    }
    return {
        "response": obj,
        "integrity": {
            "rule": RULE,
            "simulation_only": True,
            "decision_id": view["decision_id"],
            "guard_contract": view["contract"],
            "step": final["step"],
            "checkpoint": view["checkpoint"],
            "response_sha256": sha256(raw).hexdigest(),
            "response_bytes": len(raw),
            "response_origin": "unknown",
            "structure": "established",
            "decision_reproduced": True,
            "premises": terms,
            "claim_status": conjunction(terms.values()),
            "unresolved": [k for k, v in terms.items() if v == "unknown"],
            "contradicted": [k for k, v in terms.items() if v == "refuted"],
        },
    }


def pair(directory, decision_id, raw, *, step=None, checkpoint=None):
    """Read the independently selected ledger prefix, never an agent-supplied graph."""
    if directory is None:
        raise ValueError("A signed guard ledger is required")
    view = lifecycle.playback(directory, decision_id, step, checkpoint)
    if view["source"] != "ledger" or not view["reproduced"]:
        raise ValueError("Expected a reproduced ledger decision")
    return _derive(raw, view)


def verify_pair(directory, decision_id, raw, provided, *, step=None, checkpoint=None):
    # Rebuild the full pair, including the original-byte binding. Never take the
    # step, checkpoint, or expected response from the supplied companion.
    expected = pair(directory, decision_id, raw, step=step, checkpoint=checkpoint)

    def encode(value):
        return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))

    if encode(provided) != encode(expected):
        raise ValueError("Pair does not match response bytes and selected ledger prefix")
    return expected


def capture(directory, decision_id, run, *args, **kwargs):
    """Host boundary for one completed, non-streaming bytes response.

    Call the supplied runtime once. Keep the original outside the companion.
    This is not an action dispatcher; a failed check must not retry the run.
    """
    raw = run(*args, **kwargs)
    return raw, pair(directory, decision_id, raw)


def register(sub):
    cmd = sub.add_parser(
        "integrity", help="Pair a typed refund response with independent replay, or recheck a pair"
    )
    cmd.add_argument("directory", type=Path)
    cmd.add_argument("decision_id")
    cmd.add_argument("response", type=Path)
    cmd.add_argument("--step", type=int, help="Explicit historical prefix (default: latest)")
    cmd.add_argument("--checkpoint", help="Independently retained digest of that prefix")
    cmd.add_argument(
        "--check", type=Path, help="Compare a supplied pair against full recomputation"
    )


def command(args):
    raw = guard._read(args.response)
    options = dict(step=args.step, checkpoint=args.checkpoint)
    if args.check is None:
        return pair(args.directory, args.decision_id, raw, **options)
    return verify_pair(
        args.directory, args.decision_id, raw, document(guard._read(args.check)), **options
    )
