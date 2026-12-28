"""One-off public metadata collection. Not imported by the offline experiment.

Run from the repository root with PyYAML 6.0.3. Never execute workflow contents.
"""

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from graphlib import TopologicalSorter
from pathlib import Path
from typing import Any
from urllib.parse import quote
from urllib.request import urlopen

import yaml  # type: ignore[import-untyped]

# Repo, release, upstream license pointer (repository-level, not per-file grants).
FRAME = (
    ("pytest-dev/pytest", "8.4.1", "LICENSE"),
    ("python/cpython", "v3.13.5", "LICENSE"),
    ("numpy/numpy", "v2.3.0", "LICENSE.txt"),
    ("pandas-dev/pandas", "v2.3.0", "LICENSE"),
    ("scipy/scipy", "v1.15.3", "LICENSE.txt"),
    ("scikit-learn/scikit-learn", "1.7.0", "COPYING"),
    ("astral-sh/ruff", "0.12.0", "LICENSE"),
    ("astral-sh/uv", "0.7.13", "LICENSE-MIT"),
    ("pypa/pip", "25.1.1", "LICENSE.txt"),
    ("huggingface/transformers", "v4.52.4", "LICENSE"),
    ("denoland/deno", "v2.3.6", "LICENSE.md"),
    ("vitejs/vite", "v6.3.5", "LICENSE"),
)
LIMIT = 256 * 1024
OUTPUT = Path(__file__).resolve().parents[2] / "reports/planning-125/workflows.json"


class MappingLoader(yaml.BaseLoader):  # type: ignore[misc]
    """Strings throughout: e.g., YAML 1.1 must not coerce `on` to True."""

    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(yaml.AliasEvent):
            raise ValueError("alias")
        return super().compose_node(parent, index)

    def construct_mapping(self, node: Any, deep: bool = False) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in node.value:
            name = self.construct_object(key)
            if not isinstance(name, str) or name == "<<" or name in result:
                raise ValueError("duplicate, merge or complex key")
            result[name] = self.construct_object(value)
        return result


def project(data: bytes) -> dict[str, list[str]]:
    root = yaml.load(data, Loader=MappingLoader)
    jobs = root.get("jobs") if isinstance(root, dict) else None
    if not isinstance(jobs, dict) or not 1 <= len(jobs) <= 64:
        raise ValueError("job count or shape")
    if len({k.lower() for k in jobs}) != len(jobs):
        raise ValueError("case collision")
    graph: dict[str, list[str]] = {}
    for key, job in jobs.items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", key) or not isinstance(job, dict):
            raise ValueError("job ID or shape")
        needs = job.get("needs", [])
        if isinstance(needs, str):
            needs = [needs]
        if not isinstance(needs, list) or not all(isinstance(x, str) and x in jobs for x in needs):
            raise ValueError("needs shape or missing ID")
        if len(set(needs)) != len(needs):
            raise ValueError("duplicate dependency")
        graph[key] = sorted(needs)
    try:
        TopologicalSorter(graph).prepare()
    except ValueError:
        raise ValueError("cycle") from None
    return graph


def fetch(url: str, limit: int) -> bytes:
    for attempt in range(3):
        try:
            with urlopen(url, timeout=12) as response:
                body: bytes = response.read(limit + 1)
                if len(body) > limit:
                    raise ValueError("oversize")
                return body
        except OSError:
            if attempt == 2:
                raise
    raise AssertionError


def collect(source: tuple[str, str, str]) -> dict[str, Any]:
    repo, tag, license_path = source
    url = f"https://api.github.com/repos/{repo}/contents/.github/workflows?ref={tag}"
    listing = json.loads(fetch(url, 4_000_000))
    if len(listing) >= 1000:
        raise ValueError("possibly truncated listing")
    candidates = sorted(
        (f for f in listing if f["type"] == "file" and f["name"].endswith((".yaml", ".yml"))),
        key=lambda f: f["name"],
    )
    files: dict[str, Any] = {}
    for i, item in enumerate(candidates):
        record = files[item["name"]] = {"blob": item["sha"], "bytes": item["size"]}
        if i >= 30 or item["size"] > LIMIT:
            record["excluded"] = "file cap" if i >= 30 else "size cap"
            continue
        data = fetch(f"https://raw.githubusercontent.com/{repo}/{tag}/{quote(item['path'])}", LIMIT)
        blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if blob != item["sha"] or len(data) != item["size"]:
            raise ValueError(f"source mismatch: {repo} {item['name']}")
        try:
            record["jobs"] = project(data)
        except (yaml.YAMLError, RecursionError):
            record["excluded"] = "YAML syntax or depth"
        except ValueError as error:
            record["excluded"] = str(error)
    print(repo, len(files), flush=True)
    return {
        "listing": url,
        "license": f"https://github.com/{repo}/blob/{tag}/{license_path}",
        "files": files,
    }


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(collect, FRAME))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("x") as out:
        json.dump(rows, out, indent=2, sort_keys=True)
        out.write("\n")
