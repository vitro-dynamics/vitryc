"""Create an isolated, verified private release set. No network publishing or production keys."""

import argparse
from email.parser import BytesParser
from hashlib import sha256
import json
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .check_core import verify
from .stage_core import git

NAMESPACE = "vitryc-release-v1"


def digest(data):
    return sha256(data).hexdigest()


def inventory(wheel):
    with ZipFile(wheel) as bundle:
        (name,) = [n for n in bundle.namelist() if n.endswith(".dist-info/METADATA")]
        metadata = BytesParser().parsebytes(bundle.read(name))
        if (
            metadata["Name"] != "vitryc"
            or metadata["Author"] != "Vitro Dynamics Limited"
            or metadata.get_all("Requires-Dist")
        ):
            raise ValueError("Unexpected core package or dependencies")
        version = metadata["Version"]
        ref = "pkg:pypi/vitryc@" + version
        component = {
            "type": "library",
            "name": "vitryc",
            "version": version,
            "publisher": "Vitro Dynamics Limited",
            "purl": ref,
            "bom-ref": ref,
            "hashes": [{"alg": "SHA-256", "content": digest(wheel.read_bytes())}],
        }
        files = [
            {
                "type": "file",
                "name": n,
                "bom-ref": "wheel:" + n,
                "hashes": [{"alg": "SHA-256", "content": digest(bundle.read(n))}],
            }
            for n in sorted(bundle.namelist())
        ]
        return version, dict(
            bomFormat="CycloneDX",
            specVersion="1.5",
            version=1,
            metadata={"component": component},
            components=files,
            dependencies=[{"ref": ref, "dependsOn": []}],
        )


def rehearsal(directory, manifest):
    # Disposable test principal only. Do not export an allowed_signers file as a trust anchor.
    with TemporaryDirectory() as temp:
        key = Path(temp) / "test"
        run(
            [
                "ssh-keygen",
                "-q",
                "-t",
                "ed25519",
                "-C",
                "vitryc-local-rehearsal",
                "-N",
                "",
                "-f",
                key,
            ],
            check=True,
        )
        public = key.with_suffix(".pub").read_text()
        allowed = Path(temp) / "allowed"
        allowed.write_text("rehearsal " + public)
        run(["ssh-keygen", "-Y", "sign", "-f", key, "-n", NAMESPACE, manifest], check=True)
        cmd = [
            "ssh-keygen",
            "-Y",
            "verify",
            "-f",
            allowed,
            "-I",
            "rehearsal",
            "-n",
            NAMESPACE,
            "-s",
            str(manifest) + ".sig",
        ]
        run(cmd, input=manifest.read_bytes(), check=True)
        (directory / "REHEARSAL.pub").write_text(public)


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def build(wheel, output):
    head = git("rev-parse", "HEAD").decode().strip()
    if git("status", "--porcelain"):
        raise ValueError("Commit or separately stage pending work before packaging")
    version, bom = inventory(wheel)
    archive = verify(wheel)
    if git("rev-parse", "HEAD").decode().strip() != head or git("status", "--porcelain"):
        raise ValueError("Source changed during packaging")
    files = {
        wheel.name: wheel.read_bytes(),
        f"vitryc-core-{version}.zip": archive,
        "vitryc.cdx.json": encode(bom),
    }
    if digest(files[wheel.name]) != bom["metadata"]["component"]["hashes"][0]["content"]:
        raise ValueError("Wheel changed")
    files["build.json"] = encode(
        dict(
            product="Vitryc",
            organization="Vitro Dynamics Limited",
            version=version,
            distribution="private rehearsal only; no official signature or publication authorization",
            revision=head,
            inventory_sha256=digest(git("show", head + ":release/core-files.txt")),
            python=sys.version.split()[0],
            build="Poetry 2.2.1; offline rebuild from isolated source",
            artifacts={k: digest(v) for k, v in files.items()},
        )
    )
    output.mkdir(mode=0o700)
    for name, contents in files.items():
        with (output / name).open("xb") as f:
            f.write(contents)
    manifest = output / "SHA256SUMS"
    manifest.write_text(
        "".join(f"{digest(data)}  {name}\n" for name, data in sorted(files.items()))
    )
    rehearsal(output, manifest)
    run(["sha256sum", "--strict", "-c", "SHA256SUMS"], check=True, cwd=output)
    print(
        "PRIVATE ONLY: release rehearsal verified; no production trust, licensing or hosting implied"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("directory", type=Path, help="New private directory")
    args = parser.parse_args()
    build(args.wheel, args.directory)
