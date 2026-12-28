"""Run with an installed Vitryc wheel. No accounts or persistent files needed."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from vitryc import Vitryc


def main():
    with TemporaryDirectory() as tmp:
        project = Path(tmp) / "release-review"
        gx = Vitryc.init(project)
        trace = json.loads((project / "trace.json").read_text(encoding="utf-8"))
        for tick in (21, 25, 30):
            view = gx.verify(trace, contract="publish-v1", at=20, known=tick)
            print(f"+{tick}: {view['status']}", view["next"] or view["failed"])

        saved = gx.ingest(trace, contract="publish-v1", expected_version=0)
        change = Vitryc(project).compare(
            saved["run"], version=saved["version"], at=20, before=25, after=30
        )
        print("Reopened:", change)


if __name__ == "__main__":
    main()
