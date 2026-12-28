"""Build and cross-check the offline workbench and companion Python kit."""

from hashlib import sha256
from io import BytesIO
from neural_lab.canvas import execute
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from lab.studies.localization import localize
from neural_lab.protocol import read, validate
from tools import package_neural_lab as kit
from .build import HERE, ROOT, standalone


def check(page: Path) -> None:
    # Happy DOM executes the script. Only call this on our own freshly built page.
    dom = ROOT.parent / "src/studio/web/node_modules/happy-dom/lib/index.js"
    study = page.with_name("studies.json")
    panel = page.with_name("panel.json")
    graph = page.with_name("graph.json")
    for script, output in [
        ("smoke.mjs", study),
        ("panel-smoke.mjs", panel),
        ("canvas-smoke.mjs", graph),
    ]:
        run(["node", HERE / script, page, dom, output], check=True)
    validate(read(panel))
    job = page.with_name("job")
    job.mkdir()
    branches = execute(read(graph), job, {}, lambda _: None)["branches"]
    for web, local in zip(read(graph.with_suffix(".json.result")), branches, strict=True):
        for key in ("model", "site", "id", "rows", "evaluations"):
            if web[key] != local[key]:
                raise ValueError(f"Offline graph disagrees with Python: {key}")
        for split in ("discovery", "replication"):
            for key, val in web["finding"][split].items():
                if local["finding"][split][key] != val:
                    raise ValueError(f"Offline graph disagrees with Python: {split}/{key}")
    if [b["evaluations"] for b in branches] != [
        {"evaluation-5": "replicated_exchange"},
        {"evaluation-7": "baseline_errors"},
    ]:
        raise ValueError("Graph editor and Python runner disagree")
    results = []
    for measurement in read(study):
        sites = localize(measurement)["sites"]
        results.append([k for k, v in sites.items() if v["status"] == "replicated_exchange"])
    if results != [["channel-3"], [], [], [], [], ["channel-6"]]:
        raise ValueError("Browser controls disagree with the independent Python scorer")


def package() -> None:
    dest = ROOT.parent / "dist/neural-lab"
    dest.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=dest) as tmp:
        page = Path(tmp) / "Neural.html"
        page.write_text(standalone(), encoding="utf-8")
        check(page)
        runner = kit.build()
        kit.verify(runner)
        files = {page.name: page.read_bytes(), "start.py": (HERE / "start.py").read_bytes()}
        with ZipFile(BytesIO(runner)) as standalone_runner:
            for name in standalone_runner.namelist():
                files["runner/" + name.split("/", 1)[1]] = standalone_runner.read(name)
        files["START.txt"] = (
            "Open Neural.html in a browser. Try Swap channel 3, then Try a hidden channel. "
            "Synthetic graphs run offline. For real models or automatic run folders, run "
            "python3 start.py from here (Python 3.10+). Open the printed address. See runner/README.md "
            "for checkpoint setup. No model weights included. Keep runs private.\n"
        ).encode()
        files["SHA256SUMS"] = "".join(
            f"{sha256(data).hexdigest()}  {name}\n" for name, data in files.items()
        ).encode()
        bundle = Path(tmp) / "Vitryc-Neural-Lab.zip"
        with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr("Vitryc-Neural-Lab/" + name, data)
        for name, data in files.items():
            (dest / name).parent.mkdir(exist_ok=True, parents=True)
            (dest / name).write_bytes(data)
        (dest / "neural-lab-runner.zip").write_bytes(runner)
        bundle.replace(dest / bundle.name)
    print(f"Verified Playground and Prompt designer exports. Open {dest / 'Neural.html'}")


if __name__ == "__main__":
    package()
