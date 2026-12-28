"""Read only nominated public workflow attempts; retain no logs or contributor data."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def capture():
    src = Path(__file__).resolve().parents[1] / "studies" / "actions66.json"
    rows = []
    for repo, workflows in json.loads(src.read_bytes())["repositories"].items():
        for wf in workflows:
            for run, head, count, created, _, last in wf["rows"]:
                if count == 1:
                    continue
                attempts = []
                for i in range(1, count + 1):
                    url = f"https://api.github.com/repos/{repo}/actions/runs/{run}/attempts/{i}"
                    try:
                        with urlopen(
                            Request(url, headers={"User-Agent": "vitryc-replay"}), timeout=12
                        ) as response:
                            r = json.load(response)
                        actual = (
                            r["repository"]["full_name"],
                            r["id"],
                            r["workflow_id"],
                            r["run_attempt"],
                            r["head_sha"],
                            r["created_at"],
                        )
                        if actual != (repo, run, wf["id"], i, head, created):
                            result = {"error": "identity mismatch"}
                        elif r["status"] != "completed" or not r.get("conclusion"):
                            result = {"error": "not complete"}
                        else:
                            result = {"conclusion": r["conclusion"]}
                    except HTTPError as exc:
                        result = {"error": f"HTTP {exc.code}"}
                    except (URLError, TimeoutError):
                        result = {"error": "unavailable"}
                    attempts.append(result)
                    print(repo, run, i, result, file=sys.stderr)
                rows.append(
                    dict(
                        repo=repo,
                        run=run,
                        head=head,
                        workflow=wf["id"],
                        final=last,
                        attempts=attempts,
                    )
                )
    return {"captured": datetime.now(timezone.utc).isoformat(), "runs": rows}


if __name__ == "__main__":
    if len(sys.argv) != 2 or Path(sys.argv[1]).exists():
        raise SystemExit("Usage: python tools/capture_attempts70.py NEW_FILE")
    data = capture()
    with Path(sys.argv[1]).open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
