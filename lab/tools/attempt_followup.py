"""Experiment 70B: preserve observed response identities and timestamps separately."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = "https://api.github.com/repos/pydantic/pydantic/actions/"


def get(path):
    with urlopen(
        Request(BASE + path, headers={"User-Agent": "vitryc-replay"}), timeout=12
    ) as response:
        return json.load(response)


def inspect(row):
    run, head, count, created, updated, final = row
    attempts = []
    for number in range(1, count + 1):
        try:
            r = get(f"runs/{run}/attempts/{number}")
            record = {
                key: r[key]
                for key in (
                    "id",
                    "workflow_id",
                    "head_sha",
                    "run_attempt",
                    "created_at",
                    "status",
                    "conclusion",
                )
            }
            record["repository"] = {"full_name": r["repository"]["full_name"]}
        except HTTPError as exc:
            record = {"error": f"HTTP {exc.code}"}
        except (URLError, TimeoutError):
            record = {"error": "unavailable"}
        attempts.append(record)
    print(run, count, [r.get("conclusion", r.get("error")) for r in attempts], file=sys.stderr)
    return {"selection": row, "attempts": attempts}


def capture():
    src = Path(__file__).resolve().parents[1] / "studies" / "actions66.json"
    first = json.loads(src.read_bytes())["repositories"]["pydantic/pydantic"][0]["rows"]
    ids = {r[0] for r in first}
    heads = {r[1] for r in first}
    raw = get("workflows/52902/runs?event=pull_request&status=completed&per_page=100&page=2")[
        "workflow_runs"
    ]
    second = []
    for item in raw:
        if (
            item["workflow_id"],
            item["repository"]["full_name"],
            item["event"],
            item["status"],
        ) != (52902, "pydantic/pydantic", "pull_request", "completed"):
            raise ValueError("Record outside sample")
        if item["id"] not in ids and item["head_sha"] not in heads:
            second.append(
                [
                    item[k]
                    for k in (
                        "id",
                        "head_sha",
                        "run_attempt",
                        "created_at",
                        "updated_at",
                        "conclusion",
                    )
                ]
            )
    remaining = 16
    selected = []
    eligible = [row for row in second if row[2] > 1]
    for row in eligible:
        if row[2] > remaining:
            break
        selected.append(inspect(row))
        remaining -= row[2]
    return dict(
        page_size=len(raw),
        overlap=len(raw) - len(second),
        eligible=len(eligible),
        excluded=len(eligible) - len(selected),
        replication=selected,
        diagnostic=[inspect(r) for r in first if r[2] > 1],
        captured=datetime.now(timezone.utc).isoformat(),
    )


if __name__ == "__main__":
    if len(sys.argv) != 2 or Path(sys.argv[1]).exists():
        raise SystemExit("Usage: python tools/attempt_followup.py NEW_FILE")
    data = capture()
    with Path(sys.argv[1]).open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
