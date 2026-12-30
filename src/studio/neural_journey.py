"""Cross-check the freshly built offline page, local runner and scorer without model dependencies."""

from contextlib import contextmanager
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import urlopen

from src.neural.canvas import execute
from src.neural.localization import localize
from src.neural.protocol import SPLITS, read, validate
from src.neural.server import Server as Canvas
from src.studio.api.app import assets
from src.studio.api.server import Server as Studio

WEB = Path(__file__).resolve().parents[2] / "src/studio/web"


@contextmanager
def serving(server):
    with server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            yield f"http://{server.host}/"
        finally:
            server.shutdown()
            thread.join()


def check(tmp):
    page = WEB / "dist/Neural.html"
    with serving(Studio(None, assets())) as url:
        with urlopen(url + "tools/Neural.html", timeout=5) as response:
            assert response.read() == page.read_bytes()
            assert "connect-src 'none'" in response.headers["Content-Security-Policy"]

    def browser(kind, output, *args):
        subprocess.run(
            ["node", WEB / f"test/{kind}-smoke.mjs", page, "happy-dom", output, *args],
            check=True,
            timeout=30,
        )

    browser("panel", tmp / "panel.json")
    validate(read(tmp / "panel.json"))
    browser("bench", tmp / "bench.json")
    matches = []
    for study in read(tmp / "bench.json"):
        findings = localize(study)["sites"]
        matches.append(
            [s for s, result in findings.items() if result["status"] == "replicated_exchange"]
        )
    assert matches == [["channel-3"], [], [], [], [], ["channel-6"]]

    browser("canvas", tmp / "graph.json")
    out = tmp / "rescore"
    out.mkdir()
    result = execute(read(tmp / "graph.json"), out, {}, lambda _: None)
    assert read(tmp / "graph.json.study") == read(out / "branch-1/study.json")
    for offline, runner in zip(read(tmp / "graph.json.result"), result["branches"], strict=True):
        for key in ("id", "model", "revision", "contrast", "site", "rows", "evaluations"):
            assert offline[key] == runner[key], key
        for split in SPLITS:
            for key in ("baseline", "finding"):
                for field, value in offline[key][split].items():
                    assert runner[key][split][field] == value, (key, split, field)

    # The connected page starts from the default prompt panel rather than the guided refund.
    runs = tmp / "runs"
    with serving(Canvas(page, runs, {})) as url:
        browser("canvas", tmp / "connected.json", url)
    (folder,) = runs.iterdir()
    assert read(folder / "graph.json") == read(tmp / "connected.json")
    assert len(read(folder / "result.json")["branches"]) == 2
    print("Studio delivery, offline decisions, Python scoring and loopback capture agree.")


if __name__ == "__main__":
    with TemporaryDirectory() as work:
        check(Path(work))
