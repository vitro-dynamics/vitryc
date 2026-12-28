"""Send a real, local, metadata-only execution to a running Studio. No provider required."""

from argparse import ArgumentParser
from getpass import getpass
from uuid import uuid4

from vitryc.capture import observe, submit, SubmissionError
from .api.evidence import template, playback


def main() -> int:
    p = ArgumentParser(description=__doc__)
    p.add_argument("url", help="Local Studio address printed by the server")
    p.add_argument("project", help="Project UUID from Connect")
    args = p.parse_args()
    token = getpass("Studio writer or owner token (hidden): ")
    with observe("replay-" + uuid4().hex[:12], source="sdk-example") as run:
        with run.span("load.refund", kind="tool"):
            request = template()
        with run.span("core.playback"):
            finding = playback(request)
    print(
        "Policy finding:", finding["frames"][-1]["status"], "· execution:", run.export()["status"]
    )
    try:
        saved = submit(
            run.export(), base_url=args.url.rstrip("/"), project=args.project, token=token
        )
    except (ValueError, SubmissionError):
        print("Capture not confirmed. Check address, project ID, token and Studio activity.")
        return 1
    print("Received and pinned:", saved["pin"])
    print(f"{args.url.rstrip('/')}/#/{args.project}/case/{saved['id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
