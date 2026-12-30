"""Host-only verification of detached OpenSSH reviewer signatures on complete evidence."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
import time

from vitryc.integrations import coding
from vitryc.rules import contracts
from vitryc.adapters import _int, document

NAMESPACE = "argus-review-v1"


def register(sub):
    cmd = sub.add_parser(
        "attested",
        help="Verify a signed evidence bundle, freshness and explicit scope; CI exit codes",
    )
    cmd.add_argument("file", type=Path)
    cmd.add_argument("--signature", required=True, type=Path)
    cmd.add_argument("--allowed-signers", required=True, type=Path)
    cmd.add_argument("--signer", required=True)
    cmd.add_argument(
        "--max-age", required=True, type=int, help="Maximum observation age in seconds"
    )
    cmd.add_argument(
        "--run", required=True, help="Expected run ID; coding uses TASK:HEAD:execution"
    )
    cmd.add_argument(
        "--contract",
        required=True,
        help="Pinned contract ID or @coding for a full witnessed coding bundle",
    )
    cmd.add_argument("--base", help="Required independent base SHA for @coding")


def check_signature(raw, signature, allowed_signers, signer, namespace, *, identify_key=False):
    """Verify precisely the bytes the caller parses, under a purpose-specific namespace."""
    try:
        result = subprocess.run(
            [
                "ssh-keygen",
                "-Y",
                "verify",
                "-n",
                namespace,
                "-I",
                signer,
                "-f",
                str(allowed_signers.resolve()),
                "-s",
                str(signature.resolve()),
            ],
            input=raw,
            stdout=subprocess.PIPE if identify_key else subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("Signature verification timed out") from None
    if result.returncode:
        raise ValueError("Reviewer signature not accepted")
    if identify_key:
        # Only the optional two-source policy needs key identity. Trust the
        # verified key reported by OpenSSH, not key names from the records.
        prefix = f'Good "{namespace}" signature for {signer} with ED25519 key '
        match = re.fullmatch(
            re.escape(prefix.encode()) + rb"(SHA256:[A-Za-z0-9+/]{43})", result.stdout.strip()
        )
        if not match:
            raise ValueError("Expected an identifiable plain Ed25519 signing key")
        return match[1].decode("ascii")


def verify(args):
    if not re.fullmatch("[A-Za-z0-9_.@+-]{1,120}", args.signer):
        raise ValueError("Expected an explicit reviewer identity")
    age = _int(args.max_age)
    with args.file.open("rb") as stream:
        raw = stream.read(65537)
    if not 0 < len(raw) <= 65536:
        raise ValueError("Use a signed bundle of 1–65536 bytes")
    check_signature(raw, args.signature, args.allowed_signers, args.signer, NAMESPACE)
    doc = document(raw)
    now = int(time.time())
    if args.contract == "@coding":
        view = coding.audit(doc)
        if view["timing_basis"] != "execution" or doc["approval"]["base"] != args.base:
            raise ValueError("Expected a matching base and witnessed execution policy")
        graph = view["doc"]
        times = [
            r["observed_at"]
            for r in [doc.get("repository"), doc.get("execution"), *doc["receipts"]]
            if r is not None
        ]
        times.append(doc["claim"]["reported_at"])
        view = {k: view[k] for k in ("status", "failed", "pending", "ignored", "execution_status")}
    else:
        if args.base is not None:
            raise ValueError("--base is only for @coding")
        if not isinstance(doc, dict) or doc.get("engine") != "contract-v1":
            raise ValueError("Sign the complete pinned contract graph, not a bare trace")
        graph = contracts.bind(doc, args.contract)
        view = contracts.claim(graph, args.contract, now, now)
        times = [row["seen"] for row in graph["events"]]
        view = {
            k: view[k] for k in ("status", "evidence_state", "failed", "missing", "pending", "next")
        }
    if graph["run"] != args.run:
        raise ValueError("Unexpected signed run")
    if any(not 0 <= now - _int(t) <= age for t in times):
        raise ValueError("Stale or future evidence; obtain a fresh observation")
    return {
        **view,
        "run": args.run,
        "contract": args.contract,
        "signer": args.signer,
        "sha256": sha256(raw).hexdigest(),
        "verified_at": now,
        "oldest_observation": min(times, default=None),
        "max_age": age,
    }
