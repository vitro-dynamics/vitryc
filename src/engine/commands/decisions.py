"""Pinned gate, diagnostic claim, explicit ingestion and policy evaluation."""

from pathlib import Path
import sys

from vitryc import adapters, sdk
from vitryc.authorization import coverage, once
from vitryc.journal import history
from vitryc.sdk import claims
from vitryc.rules import contracts, gate
from vitryc.rules.policy import evaluate
from vitryc.rules.orders import evaluate_order


def register(add):
    review = add("review-claim", help="Review one proposed label against an independent record")
    review.add_argument("request", type=Path, help="Host-selected question plus proposed label")
    review.add_argument("snapshot", type=Path, help="Independent source JSON")
    origin = review.add_mutually_exclusive_group(required=True)
    origin.add_argument(
        "--trusted-local", action="store_true", help="Use host-trusted bytes, no authentication"
    )
    origin.add_argument("--signature", type=Path, help="Source's detached OpenSSH signature")
    review.add_argument("--allowed-signers", type=Path)
    review.add_argument("--witness-source", help="Require a second, distinct source principal")
    review.add_argument("--witness", type=Path, help="Second source snapshot of the same record")
    review.add_argument("--witness-signature", type=Path, help="Second source's detached signature")
    review.add_argument("--check", type=Path, help="Recompute and compare a saved receipt")
    record = add(
        "signed-record", help="Retrieve a historical witnessed decision, not a new clearance"
    )
    record.add_argument("run")
    record.add_argument("--version", type=int)
    signed = add("signed-gate", help="Verify signed source coverage before a pinned decision")
    signed.add_argument(
        "request", type=Path, help="Independent operator scope and high-water marks"
    )
    signed.add_argument(
        "--source", action="append", nargs=3, required=True, metavar=("AGENT", "JSON", "SIG")
    )
    signed.add_argument("--allowed-signers", required=True, type=Path)
    signed.add_argument(
        "--consume",
        nargs=2,
        metavar=("WITNESS", "CLOSE_SIGNATURE"),
        help="Require an independent count witness and spend the challenge in this project",
    )
    signed.add_argument(
        "--match-contents",
        action="store_true",
        help="Require --consume witness to independently match every ordered source record",
    )
    signed.add_argument("--max-age", type=int, required=True, help="Maximum closure age in seconds")
    ingest = add("ingest", help="Explicitly save a contract-bound trace with a version check")
    ingest.add_argument("file", help="Full trace JSON file or - for stdin")
    ingest.add_argument("--contract", required=True)
    ingest.add_argument(
        "--expected-version",
        required=True,
        type=int,
        help="0 to create, otherwise the last saved version",
    )
    decision = add("gate", help="Check a pinned contract and expected run; clear alone exits 0")
    decision.add_argument("file", help="Minimal trace JSON file or - for stdin (1 MiB max)")
    decision.add_argument("--trace-pin", help="Require the exact previously recorded trace digest")
    for flag in ("contract", "pin", "run"):
        decision.add_argument("--" + flag, required=True)
    for flag in ("at", "known"):
        decision.add_argument("--" + flag, type=int, required=True)
    claim = add("claim", help="check an independent evidence contract")
    claim.add_argument("file")
    claim.add_argument(
        "--gate",
        action="store_true",
        help="Exit 0 for clear, 1 for violation, 3 for unknown, 2 for errors",
    )
    claim.add_argument("--contract", required=True)
    claim.add_argument("--at", type=int, help="Occurrence cutoff (required for a finding)")
    claim.add_argument("--known", type=int, help="Knowledge cutoff (required for a finding)")
    claim.add_argument(
        "--graph", action="store_true", help="emit the full bound graph for explicit save"
    )
    add(
        "evaluate-order", help="Exact nonnegative integer comparisons (up to six fields)"
    ).add_argument("file")
    add("evaluate", help="evaluate a policy JSON document or - for stdin").add_argument("file")


def _signed(args):
    if len(args.source) > 16:
        raise ValueError("Maximum 16 sources")
    with args.request.open("rb") as stream:
        raw = stream.read(coverage.LIMIT + 1)
    if len(raw) > coverage.LIMIT:
        raise ValueError("Request exceeds 1 MiB")
    request = adapters.document(raw.decode("utf-8"))
    sources = {}
    remaining = coverage.LIMIT
    for agent, path, sig in args.source:
        if agent in sources:
            raise ValueError("Duplicate source")
        with Path(path).open("rb") as stream:
            payload = stream.read(remaining + 1)
        remaining -= len(payload)
        if remaining < 0:
            raise ValueError("Signed records exceed 1 MiB")
        sources[agent] = (payload, Path(sig))
    if args.match_contents and not args.consume:
        raise ValueError("--match-contents requires --consume")
    if args.consume:
        return once.consume(
            request=request,
            sources=sources,
            allowed_signers=args.allowed_signers,
            max_age=args.max_age,
            witness=args.consume[0],
            witness_signature=args.consume[1],
            match_contents=args.match_contents,
        )
    return coverage.decide(
        request=request, sources=sources, allowed_signers=args.allowed_signers, max_age=args.max_age
    )


def _gate(args):
    if args.file == "-":
        raw = sys.stdin.buffer.read(1_048_577)
    else:
        with Path(args.file).open("rb") as stream:
            raw = stream.read(1_048_577)
    if len(raw) > 1_048_576:
        raise ValueError("Gate trace exceeds 1 MiB")
    return gate.decide(
        adapters.document(raw.decode("utf-8")),
        contract=args.contract,
        pin=args.pin,
        run=args.run,
        at=args.at,
        known=args.known,
        trace_pin=args.trace_pin,
    )


def _review_claim(args):
    def read(path):
        with path.open("rb") as stream:
            raw = stream.read(claims.LIMIT + 1)
        if len(raw) > claims.LIMIT:
            raise ValueError("Review file exceeds 1 MiB")
        return raw

    if bool(args.signature) != bool(args.allowed_signers):
        raise ValueError("Supply --signature and --allowed-signers together")
    request = adapters.document(read(args.request).decode("utf8"))
    raw = read(args.snapshot)
    check = read(args.check) if args.check else None
    witness = (args.witness_source, args.witness, args.witness_signature)
    if any(item is not None for item in witness):
        if not all(witness) or not args.signature:
            raise ValueError("Witness review requires both signatures, source and witness snapshot")
        return claims.review_corroborated(
            request, raw, signature=args.signature, allowed_signers=args.allowed_signers,
            witness_source=args.witness_source, witness=read(args.witness),
            witness_signature=args.witness_signature, check=check,
        )
    if args.signature:
        return claims.review_signed(
            request,
            raw,
            signature=args.signature,
            allowed_signers=args.allowed_signers,
            check=check,
        )
    return claims.review_claim(request, adapters.document(raw.decode("utf8")), check=check)


def run(args, parser):
    if args.action == "review-claim":
        return _review_claim(args)
    if args.action == "signed-record":
        return once.lookup(args.run, version=args.version)
    if args.action == "signed-gate":
        return _signed(args)
    if args.action == "gate":
        return _gate(args)
    text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
    if args.action == "evaluate-order":
        return evaluate_order(**adapters.policy_input(text))
    if args.action == "evaluate":
        return evaluate(**adapters.policy_input(text))
    doc = adapters.document(text)
    if args.action == "ingest":
        return sdk.ingest_trace(doc, args.contract, args.expected_version)
    return _claim(args, parser, doc)


def _claim(args, parser, doc):
    if args.graph:
        if args.gate:
            parser.error("--gate needs a finding, not --graph")
        if args.at is not None or args.known is not None:
            parser.error("--graph exports the full bundle and cannot take cutoffs")
        return history.validate(contracts.bind(doc, args.contract))
    if args.at is None or args.known is None:
        parser.error("Use both --at and --known to evaluate a claim")
    return contracts.claim(doc, args.contract, args.at, args.known)
