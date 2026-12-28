"""Offline sandbox checks: python -m engineering.electric.check_sandbox -v."""

import tarfile
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import sandbox


class SandboxChecks(unittest.TestCase):
    def test_reject_system_python_before_fetch(self) -> None:
        with (
            patch("shutil.which", return_value="bwrap"),
            patch.object(sandbox, "image") as image,
            patch.object(sandbox, "sys") as runtime,
        ):
            for prefix in ("/", "/usr", "/usr/local"):
                runtime.base_prefix = prefix
                runtime.executable = str(Path(prefix) / "bin/python3.12")
                with self.assertRaisesRegex(RuntimeError, "--managed-python"):
                    sandbox.run("example", [])
            image.assert_not_called()

    def test_host_mounts_are_relocated(self) -> None:
        with (
            patch("shutil.which", return_value="bwrap"),
            patch.object(sandbox, "image", return_value=Path("/cache/image")),
            patch.object(sandbox, "__file__", "/workspace/lab/engineering/electric/sandbox.py"),
            patch.object(sandbox, "sys") as runtime,
            patch.object(Path, "is_dir", return_value=True),
            patch("subprocess.run") as run,
        ):
            runtime.base_prefix = "/opt/python"
            runtime.executable = "/opt/python/bin/python"
            runtime.path = ["/workspace/lab", "/opt/python/lib", "/srv/venv/site-packages"]
            sandbox.run("example", ["-v"])
        command = run.call_args.args[0]
        mounts = {
            command[i + 1]: command[i + 2] for i, arg in enumerate(command) if arg == "--ro-bind"
        }
        self.assertEqual(mounts.pop("/cache/image"), "/")
        self.assertTrue(all(path.startswith("/tmp/") for path in mounts.values()))
        repo = mounts["/workspace"]
        packages = mounts["/srv/venv/site-packages"]
        self.assertEqual(command[command.index("PYTHONPATH") + 1], f"{repo}:{repo}/lab:{packages}")
        interpreter = mounts["/opt/python"] + "/bin/python"
        self.assertEqual(command[-6:], ["--chdir", repo, interpreter, "-m", "example", "-v"])

    def test_unpack_checks_containment_before_unlink(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            root.mkdir()
            outside = Path(tmp) / "link"
            outside.symlink_to("missing")
            (root / "escape").symlink_to("..")
            layer = Path(tmp) / "layer.tar"
            for name in (str(outside), "../link", "escape/link", "escape/.wh.link", ".wh..."):
                with self.subTest(name=name):
                    with tarfile.open(layer, "w") as archive:
                        archive.addfile(tarfile.TarInfo(name))
                    with self.assertRaisesRegex(RuntimeError, "escapes its root"):
                        sandbox._unpack(layer, root)
                    self.assertTrue(outside.is_symlink())


if __name__ == "__main__":
    unittest.main()
