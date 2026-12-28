"""One public page per preselected workflow. Refuse to replace a frozen cohort."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

WORKFLOWS = {"tests": 3526169, "lint": 27729629, "type": 247665300}


def capture():
    data = {"repository": "psf/requests", "event": "pull_request", "workflows": {}}
    for label, wid in WORKFLOWS.items():
        url = f"https://api.github.com/repos/psf/requests/actions/workflows/{wid}/runs?event=pull_request&status=completed&per_page=100"
        with urlopen(
            Request(url, headers={"User-Agent": "vitryc-replay"}), timeout=25
        ) as response:
            result = json.load(response)
        rows = []
        for item in result["workflow_runs"]:
            if (
                item["workflow_id"] != wid
                or item["event"] != "pull_request"
                or item["status"] != "completed"
                or item["repository"]["full_name"] != "psf/requests"
            ):
                raise ValueError("Unexpected record outside the capture protocol")
            rows.append([item[k] for k in ("id", "head_sha", "run_attempt", "conclusion")])
        data["workflows"][label] = {
            "id": wid,
            "captured_utc": datetime.now(timezone.utc).isoformat(),
            "rows": rows,
        }
        print(f"{label}: {len(rows)} completed runs", file=sys.stderr)
    return data


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python tools/capture_actions65.py NEW_FILE")
    path = Path(sys.argv[1])
    if path.exists():
        raise SystemExit("Choose a new file")
    cohort = capture()
    with path.open("x", encoding="utf-8") as stream:
        json.dump(cohort, stream, separators=(",", ":"))
        stream.write("\n")
