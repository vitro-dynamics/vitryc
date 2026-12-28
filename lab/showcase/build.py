"""Compile the private, offline showcase. No operational records or external services."""

from argparse import ArgumentParser
from base64 import b64encode
from copy import deepcopy
import json
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from typing import Any

from vitryc import Vitryc
from lab.studies import value_split

HERE = Path(__file__).resolve().parent
FONTS = HERE.parents[1] / "src/studio/web/fonts"


def fixtures() -> dict[str, Any]:
    intervals = json.loads((HERE.parent / "reports/intervals-101/summary.json").read_text())
    ranges = []
    for start, end in ((17, 21), (18, 21), (18, 22)):
        key = f"b{start}-{end}"
        site = intervals["report"]["sites"].get(key)
        replicated = None
        if site:
            if site["status"] != "replicated_exchange" or site["replication"]["failed_controls"]:
                raise ValueError("Changed neural controls")
            replicated = site["replication"]["exchanged_directions"]
        ranges.append(
            dict(
                start=start,
                end=end,
                count=intervals["discovery"][key]["exchanges"],
                replication=replicated,
            )
        )
    trace = value_split.demo()
    policy: dict[int, str] = {}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for cap in range(30, 91, 5):
            definition = deepcopy(value_split.SPEC[value_split.KEY])
            key = f"preview-{cap}"
            definition["policies"]["issued-v1"]["known"]["cap"] = cap * 100
            (root / "contracts.json").write_text(json.dumps({key: definition}), encoding="utf8")
            policy[cap] = Vitryc(root).verify(trace, contract=key, at=10, known=18)["status"]
    history = value_split.run()["approval_correction"]
    if [r["safety"] for r in history] != ["unknown", "clear", "violation"] or any(
        r["processor"] != "success" for r in history
    ):
        raise ValueError("Unexpected playback")
    if any(v != ("clear" if k >= 60 else "violation") for k, v in policy.items()):
        raise ValueError("Unexpected cap behavior")
    return dict(history=history, policy=policy, ranges=ranges)


def build() -> str:
    return compile_page(HERE, fixtures())


def compile_page(source: Path, fixtures_data: object) -> str:
    css = (source / "style.css").read_text()
    for font in ("geist", "geist-mono", "doto"):
        data = b64encode((FONTS / f"{font}.woff2").read_bytes()).decode("ascii")
        css = css.replace(f"{font}.woff2", f"data:font/woff2;base64,{data}")
        license_text = (FONTS / f"{font}-LICENSE.txt").read_text()
        css += f"\n/* {font}\n{license_text} */"
    with TemporaryDirectory() as tmp:
        run(
            [
                "tsc",
                "--strict",
                "--noUncheckedIndexedAccess",
                "--target",
                "ES2022",
                "--module",
                "ES2022",
                "--moduleDetection",
                "legacy",
                "--outDir",
                tmp,
                str(source / "app.ts"),
            ],
            check=True,
        )
        js = (Path(tmp) / "app.js").read_text()
    data = json.dumps(fixtures_data, separators=(",", ":")).replace("<", r"\u003c")
    return (
        (source / "index.html")
        .read_text()
        .replace("/*STYLE*/", css)
        .replace("/*SCRIPT*/", js)
        .replace("DATA_HERE", data)
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    page = build()
    with p.parse_args().output.open("x", encoding="utf8") as f:
        f.write(page)
