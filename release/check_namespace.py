"""Check a wheel installation from outside the package, without importing vitryc."""

from importlib.metadata import distributions
from importlib.util import find_spec
import json
from pathlib import Path
import shutil
import sys


def check():
    spec = find_spec("vitryc")
    origin = Path(spec.origin).resolve() if spec and spec.origin else None
    owners, scripts = [], []
    paths = set()
    for dist in distributions():
        name = dist.metadata["Name"]
        files = dist.files or ()
        matches = [f for f in files if f.parts and f.parts[0] in ("vitryc", "vitryc.py")]
        if matches:
            owners.append(name)
            paths.update(
                Path(dist.locate_file(f)).resolve()
                for f in matches
                if str(f) == "vitryc/__init__.py"
            )
        if any(ep.group == "console_scripts" and ep.name == "vitryc" for ep in dist.entry_points):
            scripts.append(name)
    executable = shutil.which("vitryc")
    expected = ["vitryc"]
    return dict(
        import_path=str(origin) if origin else None,
        package_owners=sorted(owners),
        cli_owners=sorted(scripts),
        cli_path=executable,
        ready=bool(
            origin
            and owners == scripts == expected
            and executable
            and Path(executable).resolve().parent == Path(sys.executable).parent.resolve()
            and origin in paths
        ),
    )


if __name__ == "__main__":
    result = check()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ready"] else 1)
