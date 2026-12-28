"""Build one private, navigable, offline Studio distribution from committed fixtures."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from typing import Any
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

from engineering.shadow import evaluate, load
from tools.model_checks.final_128 import cases
from tools.model_checks.measure_126 import REPORTS, outcomes, schedule
from tools.model_checks.prose_128 import interpret
from .build import HERE, compile_page
from .builder.build import fixtures
from .neural.build import build as neural
from src.studio.api.samples import examples

PAGES = {
    "Pilot": "Pilot report",
    "Studio": "Playback",
    "Builder": "Rule builder",
    "Neural": "Neural lab",
}


def pilot() -> dict[str, Any]:
    root = REPORTS / "prose-128"
    results = json.loads((root / "summary.json").read_bytes())
    answers, stats = outcomes(root / "reason.jsonl", schedule(cases()))
    if results["accounting"] != stats:
        raise ValueError("Changed comparator log")
    labels = {"A": "supported", "B": "rejected"}
    rows = []
    for i, (d, f, t, a, b) in enumerate(cases()):
        r = interpret(d, f, t)
        if (r.value if r else None) != results["readings"][i]:
            raise ValueError("Changed interpretation")
        yes, no = answers[2 * i : 2 * i + 2]
        explanation = f"{a} → {labels[yes]}; {b} → {labels[no]}"
        rows.append(
            dict(
                domain=d,
                evidence=f,
                question=t,
                answer=a,
                reading=r.value if r else None,
                basis=r.basis if r else "",
                reason=explanation,
                pairCorrect=int(yes == "A") + int(no == "B"),
            )
        )
    folder = REPORTS / "shadow-126"
    shadow = evaluate(load(folder / "synthetic-export")).aggregate
    if json.loads((folder / "aggregate.json").read_bytes()) != shadow:
        raise ValueError("Shadow report changed")
    return dict(cases=rows, passed=results["passed"], shadow=shadow)


def navigation(active: str) -> str:
    links = "".join(
        f'<a href="{page}.html"'
        + (' aria-current="page"' if active == page else "")
        + f">{name}</a>"
        for page, name in PAGES.items()
    )
    return f'<div class="suite128" role="navigation" aria-label="Workspace">{links}</div>'


STYLE = """
.suite128{display:flex;background:#121210;justify-content:center;flex-wrap:wrap;font:13px/1.4 Geist,Arial,sans-serif}
.suite128 a{font:inherit;letter-spacing:0;color:#e9e9e4;text-decoration:none;padding:10px clamp(7px,2vw,22px);border:none;border-bottom:3px solid transparent}
.suite128 a[aria-current],.suite128 a:hover{background:#2a2a27;color:white;border-color:#ff4f00}
@media(max-width:490px){.suite128{font-size:11px}}
"""


def build(directory: Path) -> Path:
    pages = {
        "Pilot": compile_page(HERE / "pilot", pilot()),
        "Studio": compile_page(HERE / "studio", examples()),
        "Builder": compile_page(HERE / "builder", fixtures()),
        "Neural": neural(),
    }
    directory.mkdir(parents=True)
    for page, html in pages.items():
        html = html.replace("</style>", STYLE + "</style>", 1).replace(
            "<body>", "<body>" + navigation(page), 1
        )
        if 'role="navigation" aria-label="Workspace"' not in html:
            raise ValueError("Page missing navigation")
        (directory / f"{page}.html").write_text(html, encoding="utf8")
    for name in [
        "Hosted-126",
        "Shadow-126",
        "Builder-126",
        "Neural-126",
        "Studio-125",
        "Prose-128",
        "Electric",
    ]:
        copyfile(HERE.parent / "docs" / f"{name}.md", directory / f"{name}.md")
    (directory / "START.txt").write_text(
        "Extract this folder first. Open Pilot.html. Keep all pages together.\nPrivate testing only. The Markdown guides refer to the full source checkout for CLI commands and evidence links.\n"
    )
    sums = "".join(
        f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(directory.iterdir())
    )
    (directory / "SHA256SUMS").write_text(sums)
    archive = directory.with_name(directory.name + ".zip")
    with ZipFile(archive, "x") as bundle:
        for file in sorted(directory.iterdir()):
            bundle.writestr(ZipInfo(file.name), file.read_bytes(), compress_type=ZIP_DEFLATED)
    return archive


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    print(build(p.parse_args().directory))
