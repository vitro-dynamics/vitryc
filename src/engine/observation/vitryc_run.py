"""Link a host-selected tool attempt and response to a signed simulated decision."""

from hashlib import sha256
from pathlib import Path
import json

from vitryc.authorization import guard, integrity, lifecycle
from vitryc.observation import runtime

from vitryc.types import Document, PathInput

TOOL = "simulate_refund"


def correlate(
    directory: PathInput,
    decision_id: str,
    raw: bytes,
    trace: Document,
    *,
    checkpoint: str,
    call_id: str,
) -> Document:
    """The trace is never sufficient on its own. Latest evidence always wins here."""
    if checkpoint is None:
        raise ValueError("Provide a separately retained trace checkpoint")
    from copy import deepcopy

    trace = deepcopy(trace)
    state = runtime.replay(trace, checkpoint=checkpoint)
    if state["run"] != decision_id or state["response_sha256"] != sha256(raw).hexdigest():
        raise ValueError("Trace must close on this exact response and decision")
    selected = {
        event["kind"]: event
        for event in trace["events"]
        if event.get("id") == call_id and event.get("tool") == TOOL
    }
    if set(selected) != {"call", "result"} or not selected["result"]["ok"]:
        raise ValueError("Expected a completed simulated refund attempt")
    # Compare the actual tool return to the original append, not to a later
    # (possibly corrected) outcome. Do not re-run the callback during replay.
    execution = lifecycle.playback(directory, decision_id, step=2)
    event = execution["observations"][1]
    args = dict(action=execution["request"], decision_id=decision_id)
    receipt = dict(
        decision_id=decision_id,
        step=2,
        checkpoint=execution["checkpoint"],
        event=event,
        simulation_only=True,
    )
    if (
        event["kind"] != "execution"
        or selected["call"]["digest"] != runtime.fingerprint(args)
        or selected["result"]["digest"] != runtime.fingerprint(receipt)
    ):
        raise ValueError("Tool arguments or returned receipt do not match the guard execution")
    # Diagnostic measurements never substitute for any required premise.
    pair = integrity.pair(directory, decision_id, raw)
    return dict(
        pair=pair,
        observed=state,
        matched_attempt=call_id,
        scope="one simulated attempt; not coverage or authorship",
    )


def register(sub):
    cmd = sub.add_parser(
        "correlate",
        help="Link one observed simulated refund attempt to a signed ledger and current integrity pair",
    )
    cmd.add_argument("directory", type=Path)
    cmd.add_argument("decision_id")
    cmd.add_argument("response", type=Path)
    cmd.add_argument("trace", type=Path)
    cmd.add_argument("--checkpoint", required=True)
    cmd.add_argument("--call-id", required=True)
    demo = sub.add_parser(
        "runtime-demo", help="Create an offline signed Vitryc run in a new directory"
    )
    demo.add_argument("directory", type=Path)
    demo.add_argument(
        "--neural", action="store_true", help="Also run an optional tiny PyTorch CPU probe"
    )


def command(args):
    if args.action == "runtime-demo":
        return demo(args.directory, args.neural)
    return correlate(
        args.directory,
        args.decision_id,
        guard._read(args.response),
        runtime.read(args.trace),
        checkpoint=args.checkpoint,
        call_id=args.call_id,
    )


def _diagnostic(request):
    from vitryc.observation.neural_probe import probe

    try:
        import torch
        import numpy  # noqa: F401
    except ImportError:
        raise ValueError("Optional --neural requires CPU PyTorch and NumPy") from None
    with torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(84)
        model = torch.nn.Sequential(
            torch.nn.Linear(4, 8), torch.nn.ReLU(), torch.nn.Linear(8, 2)
        ).eval()
        # A synthetic two-route lookup selector, not a learned payment policy.
        inputs = torch.tensor([[0.0, 1.0, 2.0, request["amount_minor"] / 1000.0]])
        with torch.inference_mode():
            baseline = model(inputs)
        with probe(model, layers=["0", "2"]) as monitor:
            output = model(inputs)
        if not torch.equal(baseline, output):
            raise ValueError("Probe changed the measured output")
        return monitor.report(), ("lookup_order", "lookup_currency")[int(output.argmax())]


def demo(root, neural=False):
    """A local integration exercise, not a model-generated refund or live processor."""
    from tempfile import TemporaryDirectory
    import time
    from vitryc.authorization import lifecycle_demo as lab

    def save(name, data):
        (root / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    request = lab.action(int(time.time()))
    diagnostic = _diagnostic(request) if neural else None
    root.mkdir(mode=0o700, exist_ok=False)
    (root / ".gitignore").write_text("*\n", encoding="ascii")
    directory = root / "ledger"
    with TemporaryDirectory() as tmp:
        keys = Path(tmp)
        identity, approval, processor = (
            lab.make_key(keys, role) for role in (*guard.ROLES, "processor")
        )
        guard.initialize(
            directory, *(k.with_suffix(".pub") for k in (identity, approval, processor))
        )
        save("request.json", request)
        permit = guard.consume(
            directory,
            root / "request.json",
            lab.statement(identity, "identity", request),
            lab.statement(approval, "approval", request),
        )
        did = permit["decision_id"]
        if permit["decision"] != "permit":
            raise ValueError("Demo expected a permit")
        ob = runtime.Observer(did)
        if diagnostic is not None:
            metrics, route = diagnostic
            save("neural.json", metrics)
            ob.neural(metrics)
            # The routing model chooses a harmless local read, never permission.
            readers = {
                "lookup_order": lambda: request["order"],
                "lookup_currency": lambda: request["currency"],
            }
            ob.invoke("lookup-1", route, {}, readers[route])

        def simulate(*, decision_id, action):
            if action != permit["action"] or decision_id != did:
                raise ValueError("Wrong simulated request")
            return lifecycle.simulate(directory, did)

        args = dict(decision_id=did, action=request)
        ob.invoke("attempt-1", TOOL, args, simulate)
        raw = json.dumps(dict(**args, claim=integrity.SUCCESS)).encode()
        (root / "response.json").write_bytes(raw)
        checkpoint = ob.finish(raw)["checkpoint"]
        trace = ob.export()
        save("trace.json", trace)
        results = []
        for step in (2, 3, 4):
            if step == 3:
                lifecycle.observe(
                    directory,
                    did,
                    lab.observation(
                        processor, "outcome", request, did, outcome="success", effect_id="effect-84"
                    ),
                )
            elif step == 4:
                lifecycle.observe(
                    directory,
                    did,
                    lab.observation(approval, "correction", request, did, approval="no"),
                )
            report = correlate(
                directory, did, raw, trace, checkpoint=checkpoint, call_id="attempt-1"
            )
            save(f"report-{step}.json", report)
            results.append(report["pair"]["integrity"]["claim_status"])
    return dict(
        simulation_only=True,
        decision_id=did,
        call_id="attempt-1",
        trace_checkpoint=checkpoint,
        neural="tiny CPU lookup selector" if neural else "unmeasured",
        claim_history=results,
    )
