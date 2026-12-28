"""Run with the installed Vitryc wheel; no network, no model or external actions."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from vitryc import Vitryc


def demo(root):
    client = Vitryc.init(root)
    # This fixed pin is for the bundled publish-v1 policy, not a value taken from a trace.
    task = client.tasks.create(
        "release-42",
        contract="publish-v1",
        at=20,
        model="publisher",
        pin="84ef9ca724c76fe6d6439a7bc9f78a4ac8219b50c50fd22404d9cf8f183f539a",
    )
    task.claim("clear", actor="publisher", known=20, request="claim-1", expected_version=1)
    trace = json.loads((root / "trace.json").read_text())
    for version, event in enumerate(trace["events"], 2):
        task.observe(
            event,
            request="observation-" + str(version),
            expected_version=version,
            expires=35 if version == 4 else None,
            cost=1,
        )
    task = Vitryc(root).tasks.get("release-42")
    for frame in task.playback(known=35)["frames"]:
        print(frame["known"], frame["change"], frame["state"], frame["changed_fields"])
    print("Reproduce the finding at 30:", task.plan(known=30)["action"])
    print("Pending at 35:", task.status(known=35)["next"])


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        demo(Path(folder) / "demo")
