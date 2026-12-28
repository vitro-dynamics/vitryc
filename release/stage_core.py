"""Build a private, history-free candidate from an explicit inventory and verify wheel parity."""

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from subprocess import check_output
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return check_output(["git", *args], cwd=ROOT)


def selected():
    # Only committed regular files. Never stage a checkout recursively or include untracked files.
    tree = git("rev-parse", "HEAD").decode().strip()
    inventory = git("show", tree + ":release/core-files.txt").decode().splitlines()
    names = git("ls-tree", "-r", "--name-only", tree).decode().splitlines()
    if sorted(set(inventory)) != inventory or not set(inventory) <= set(names):
        raise ValueError("Invalid source inventory")
    files = {}
    for entry in git("ls-tree", "-r", tree, "--", *inventory).decode().splitlines():
        meta, name = entry.split("\t")
        mode, kind, oid = meta.split()
        if mode not in ("100644", "100755") or kind != "blob" or name not in inventory:
            raise ValueError("Expected regular file")
        target = name.removeprefix("release/core/")
        if (
            not re.fullmatch(
                r"(?:src/engine|tests|examples)/[A-Za-z0-9_./-]+\.(?:py|json|html)|(?:README|CONTRIBUTING|SECURITY)\.md|src/engine/py\.typed|portable/verify\.mjs|(?:ci|run)\.py|pyproject\.toml",
                target,
            )
            or ".." in target
            or target in files
        ):
            raise ValueError("Unexpected source path")
        content = git("cat-file", "blob", oid)
        content.decode("utf-8")
        if name == "pyproject.toml":
            # The standalone source has no private lab, compose, or dev dependency groups.
            first, rest = content.split(b"[tool.poetry.group.", 1)
            content = first + b"[build-system]" + rest.split(b"[build-system]", 1)[1]
        files[target] = content
    if len(files) != len(inventory):
        raise ValueError("Incomplete inventory")
    return files


def verify_payload(files, wheel):
    version = re.search(rb'^version = "([a-z0-9.]+)"$', files["pyproject.toml"], re.M)[1].decode()
    if wheel.name != f"vitryc-{version}-py3-none-any.whl":
        raise ValueError("Wheel version mismatch")
    with ZipFile(wheel) as z:
        payload = {
            "vitryc/" + k.removeprefix("src/engine/"): v
            for k, v in files.items()
            if k.startswith("src/engine/")
        }
        dist = f"vitryc-{version}.dist-info/"
        expected = set(payload) | {
            dist + f for f in ("METADATA", "WHEEL", "entry_points.txt", "top_level.txt", "RECORD")
        }
        if (
            len(z.namelist()) != len(expected)
            or set(z.namelist()) != expected
            or any(z.read(k) != v for k, v in payload.items())
        ):
            raise ValueError("Wheel payload does not match engine inventory")


def package(files, wheel):
    verify_payload(files, wheel)
    version = wheel.name.split("-")[1]
    buffer = BytesIO()
    manifest = "".join(f"{sha256(v).hexdigest()}  {k}\n" for k, v in sorted(files.items()))
    with ZipFile(buffer, "w") as export:
        for name, content in sorted({**files, "SHA256SUMS": manifest.encode()}.items()):
            info = ZipInfo(f"vitryc-{version}/{name}", date_time=(2020, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            export.writestr(info, content, compress_type=ZIP_DEFLATED)
    return buffer.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    archive = package(selected(), args.wheel)
    with args.output.open("xb") as f:
        f.write(archive)
    print("Private candidate only:", sha256(archive).hexdigest())
