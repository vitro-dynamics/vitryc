"""Check one host-selected JSON assertion against one observed tool return."""

from copy import deepcopy
from hashlib import sha256
from typing import Literal, Optional, TypedDict

from vitryc.adapters import _id, document
from . import runtime


class FieldCheck(TypedDict):
    run: str
    attempt: str
    field: str
    verdict: Literal["established", "refuted", "unknown"]
    reason: str


def _scalar(value):
    if type(value) is str:
        return _id(value)
    if type(value) in (int, bool):
        return value
    raise ValueError("Select a string, integer or Boolean field")


def verify_field(
    trace: dict,
    *,
    checkpoint: str,
    run: str,
    attempt: str,
    tool: str,
    arguments: dict,
    field: str,
    result: Optional[dict],
    response: Optional[bytes],
) -> FieldCheck:
    """Compare just one field, not the whole response or the truth of the upstream data.

    The host supplies the saved checkpoint, selection and expected arguments separately.
    Missing observations defer; conflicting commitments and malformed input are errors.
    """
    if checkpoint is None or type(arguments) is not dict:
        raise ValueError("Supply a retained checkpoint and expected tool arguments")
    _id(field)
    _id(attempt)
    _id(tool)
    trace = deepcopy(trace)
    state = runtime.replay(trace, checkpoint=checkpoint)
    if state["run"] != run:
        raise ValueError("Unexpected run")
    events = {e["kind"]: e for e in trace["events"] if e.get("id") == attempt}
    call = events.get("call")
    if call and (call["tool"] != tool or call["digest"] != runtime.fingerprint(arguments)):
        raise ValueError("Unexpected tool or arguments")
    observed = events.get("result")
    if result is not None:
        result = deepcopy(result)
        if (
            not observed
            or type(result) is not dict
            or runtime.fingerprint(result) != observed["digest"]
        ):
            raise ValueError("Result does not match the selected attempt")
    if response is not None:
        if type(response) is not bytes or not 0 < len(response) <= runtime.MAX_BYTES:
            raise ValueError("Use the original JSON response bytes (1–65536 bytes)")
        if sha256(response).hexdigest() != state["response_sha256"]:
            raise ValueError("Response does not match the recorded bytes")

    check: FieldCheck = dict(
        run=run, attempt=attempt, field=field, verdict="unknown", reason="missing_result"
    )
    if not observed or not observed["ok"] or result is None:
        if observed and not observed["ok"]:
            check["reason"] = "tool_failed"
        return check
    if response is None:
        return {**check, "reason": "missing_response"}
    answer = document(response.decode("utf-8"))
    if type(answer) is not dict:
        raise ValueError("Expected a JSON object response")
    if result.get(field) is None or answer.get(field) is None:
        return {**check, "reason": "missing_field"}
    actual, claimed = _scalar(result[field]), _scalar(answer[field])
    if type(actual) is not type(claimed):
        raise ValueError("Claim and result must have the same scalar type")
    if actual != claimed:
        return {**check, "verdict": "refuted", "reason": "different_value"}
    return {**check, "verdict": "established", "reason": "same_value"}
