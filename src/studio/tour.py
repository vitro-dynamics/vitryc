"""Render the compiled client with a read-only snapshot from a NEW synthetic-only database."""

from base64 import b64encode
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import uuid4

from src.studio.api.app import HERE, initialize
from src.studio.api.analytics import report
from src.studio.api.cluster import database
from src.studio.api.store import Store


def fixtures() -> dict[str, Any]:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with database(root / "postgres") as dsn:
            store = Store(dsn)
            account = initialize(root, store, demo=True)
            project = account.project
            viewer = store.issue(project, "Demo viewer", "viewer")
            reviewer = store.issue(project, "Morgan", "reviewer")
            for item in store.overview(viewer, project)["items"]:
                if item["title"] == "Processor correction":
                    detail = store.detail(viewer, project, item["id"])
                    store.append(
                        reviewer,
                        project,
                        item["id"],
                        dict(
                            submission=str(uuid4()),
                            expected_version=0,
                            pin=detail["pin"],
                            before=12,
                            after=15,
                            disposition="escalate",
                            note="The processor corrected 4,200 cents to 2,400 cents. Check the settlement record before closing this dispute.",
                        ),
                    )
            base = f"/api/projects/{project}"
            overview = store.overview(viewer, project)
            data = {
                "/api/me": {**store.me(viewer), "settings": store.settings.public()},
                base + "/overview": overview,
                base + "/revision": store.revision(viewer, project),
                base + "/activity": store.activity(viewer, project),
                base + "/report": report(overview),
            }
            for item in overview["items"]:
                data[base + "/cases/" + item["id"]] = store.detail(viewer, project, item["id"])
            return data


def build() -> None:
    web = HERE / "web" / "dist"
    css = (web / "app.css").read_text(encoding="utf8")
    for font in ("geist", "geist-mono", "doto"):
        source = HERE / "web" / "fonts" / f"{font}.woff2"
        css = css.replace(
            f"/{font}.woff2", "data:font/woff2;base64," + b64encode(source.read_bytes()).decode()
        )
    js = (web / "app.js").read_text(encoding="utf8").replace("</script", "<\\/script")
    data = json.dumps(fixtures(), separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; font-src data:; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>Vitryc Studio · Synthetic tour</title><style>{css}</style></head><body><div id="root"></div><script type="application/json" id="studio-tour">{data}</script><script>{js}</script></body></html>"""
    output = HERE / "assets" / "Tour.html"
    output.parent.mkdir(exist_ok=True)
    output.write_text(html, encoding="utf8")


if __name__ == "__main__":
    build()
