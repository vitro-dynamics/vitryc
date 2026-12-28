"""Run a module beside the official Electric release with no network but a private loopback.

Electric binds every interface and has no listen-address option, so it must never start
directly on a shared host. The pinned Docker Hub image is downloaded over HTTPS, checked
against its digests and unpacked as an ordinary user. No container daemon is involved.
"""

import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

import httpx

ELECTRIC_VERSION = "1.8.1"
# linux/amd64 manifest of docker.io/electricsql/electric:1.8.1. It pins every layer digest.
_MANIFEST = "9b4cebe2d8f51fb3ebaeb156e443ba09deaa7c9e731f146e81f7e48238bae211"
_REPOSITORY = "electricsql/electric"
_NOBODY = "65534"  # Has the passwd entry initdb requires; maps to the calling user.


def _blob(client: httpx.Client, path: str, digest: str, target: Path) -> None:
    seen = hashlib.sha256()
    with client.stream("GET", path) as response, target.open("wb") as out:
        response.raise_for_status()
        for chunk in response.iter_bytes():
            seen.update(chunk)
            out.write(chunk)
    if seen.hexdigest() != digest:
        raise RuntimeError("Electric image digest mismatch")


def _unpack(layer: Path, root: Path) -> None:
    root = root.resolve()
    with tarfile.open(layer) as archive:
        for member in archive:
            name = Path(member.name)
            if name == Path(".") and member.isdir():
                continue
            target = root / name
            # Validate before removing whiteouts or replacing links, not just at extract().
            if (
                name.is_absolute()
                or ".." in name.parts
                or not target.parent.resolve().is_relative_to(root)
            ):
                raise RuntimeError("Image layer escapes its root")
            if target.name.startswith(".wh."):
                if target.name == ".wh..wh..opq":
                    raise RuntimeError("Unsupported opaque image layer")
                basename = target.name.removeprefix(".wh.")
                if basename in ("", ".", ".."):
                    raise RuntimeError("Image layer escapes its root")
                hidden = target.with_name(basename)
                if hidden.is_dir() and not hidden.is_symlink():
                    shutil.rmtree(hidden)
                else:
                    hidden.unlink(missing_ok=True)
                continue
            # Replace files instead of writing through links from an earlier layer.
            if not member.isdir() and target.is_symlink():
                target.unlink()
            archive.extract(member, root, filter="tar")


def image() -> Path:
    """Return the unpacked release, downloading about 60 MB on first use."""
    if (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        raise RuntimeError("The live check needs Linux x86-64")
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "vitryc-electric"
    final = base / _MANIFEST[:16]
    if final.exists():
        return final
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=base) as tmp, httpx.Client(timeout=60) as anonymous:
        token = anonymous.get(
            "https://auth.docker.io/token",
            params={"service": "registry.docker.io", "scope": f"repository:{_REPOSITORY}:pull"},
        )
        token.raise_for_status()
        root = Path(tmp) / "root"
        root.mkdir()
        file = Path(tmp) / "blob"
        # httpx drops Authorization when the registry redirects to its storage host.
        with httpx.Client(
            base_url=f"https://registry-1.docker.io/v2/{_REPOSITORY}/",
            headers={
                "Authorization": f"Bearer {token.json()['token']}",
                "Accept": "application/vnd.oci.image.manifest.v1+json",
            },
            follow_redirects=True,
            timeout=60,
        ) as registry:
            _blob(registry, f"manifests/sha256:{_MANIFEST}", _MANIFEST, file)
            for layer in json.loads(file.read_bytes())["layers"]:
                digest = cast(str, layer["digest"]).removeprefix("sha256:")
                _blob(registry, f"blobs/sha256:{digest}", digest, file)
                _unpack(file, root)
        try:
            root.rename(final)
        except OSError:
            if not final.exists():  # Otherwise a concurrent run finished first.
                raise
    return final


def isolated() -> bool:
    return [name for _, name in socket.if_nameindex()] == ["lo"]


def run(module: str, arguments: list[str]) -> int:
    """Re-run a repository module inside fresh user, PID, mount and network namespaces."""
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise RuntimeError("Install bubblewrap; do not run Electric without network isolation")
    repository = Path(__file__).resolve().parents[3]
    python = Path(sys.executable).resolve()
    prefix = Path(sys.base_prefix).resolve()
    if prefix in (Path("/"), Path("/usr"), Path("/usr/local")) or not python.is_relative_to(prefix):
        raise RuntimeError("Use a self-contained Python: uv run --managed-python --python 3.12")
    command = [bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv"]
    command += ["--uid", _NOBODY, "--gid", _NOBODY, "--ro-bind", str(image()), "/"]
    command += ["--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", "/home"]
    # Only /tmp needs writable mountpoints; never overlay the image's system paths.
    command += ["--ro-bind", str(repository), "/tmp/repo", "--ro-bind", str(prefix), "/tmp/python"]
    interpreter = Path("/tmp/python") / python.relative_to(prefix)
    search = ["/tmp/repo", "/tmp/repo/lab"]
    # uv can add several environments. Leave stdlib discovery to the relocated interpreter.
    for path in map(Path, sys.path):
        if path.name != "site-packages" or not path.is_dir():
            continue
        source = path.resolve()
        if source.is_relative_to(prefix):
            continue
        destination = f"/tmp/packages-{len(search)}"
        command += ["--ro-bind", str(source), destination]
        search.append(destination)
    for name, value in {
        "PATH": "/usr/bin:/bin",
        "HOME": "/tmp",
        "LANG": "en_US.UTF-8",
        "PYTHONPATH": os.pathsep.join(search),
        "PYTHONDONTWRITEBYTECODE": "1",
    }.items():
        command += ["--setenv", name, value]
    command += ["--chdir", "/tmp/repo", str(interpreter), "-m", module, *arguments]
    return subprocess.run(command, check=False).returncode
