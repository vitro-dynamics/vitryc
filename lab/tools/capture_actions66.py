"""Freeze public completed CI workflow metadata, never fetch repository code or logs."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

WORKFLOWS = {
    "pallets/flask": [1367898, 115253103],
    "django/django": [4693886, 5147559],
    "pydantic/pydantic": [52902, 75384259],
}
FIELDS = ("id", "head_sha", "run_attempt", "created_at", "updated_at", "conclusion")


def capture():
    result = {"fields": FIELDS, "repositories": {}}
    for repo, workflows in WORKFLOWS.items():
        groups = result["repositories"][repo] = []
        for wid in workflows:
            url = f"https://api.github.com/repos/{repo}/actions/workflows/{wid}/runs?event=pull_request&status=completed&per_page=100"
            with urlopen(
                Request(url, headers={"User-Agent": "vitryc-replay"}), timeout=25
            ) as response:
                items = json.load(response)["workflow_runs"]
            rows = []
            for item in items:
                if (
                    item["workflow_id"],
                    item["event"],
                    item["status"],
                    item["repository"]["full_name"],
                ) != (wid, "pull_request", "completed", repo):
                    raise ValueError("Record outside selection")
                rows.append([item[key] for key in FIELDS])
            print(repo, wid, len(rows), file=sys.stderr)
            groups.append(
                {"id": wid, "captured": datetime.now(timezone.utc).isoformat(), "rows": rows}
            )
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2 or Path(sys.argv[1]).exists():
        raise SystemExit("Usage: python tools/capture_actions66.py NEW_FILE")
    data = capture()
    with Path(sys.argv[1]).open("x", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
        f.write("\n")
