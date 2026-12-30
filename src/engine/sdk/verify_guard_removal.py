"""Remove each fork guard in turn: python -B -m lab.verification.check_guard_removal

Works on a temporary copy of the source. For every guard it edits the shipped code so that
guard is gone, runs the guard tests, and requires them to fail. A guard whose removal goes
unnoticed is a guard nobody is testing.
"""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
GUARD, ENGINE, STUDIO = (
    "src/engine/fork_guard.py",
    "src/engine/execution.py",
    "src/studio/api/devtools.py",
)
TESTS = (
    "src.engine.sdk.test_fork_guard",
    "src.engine.sdk.test_phase6_integrity",
    "src.studio.test_local_studio_e2e.StudioForkIsolationTests",
)
# name: (file, shipped code, code without the guard)
GUARDS = {
    "a fork gets its own process": (
        ENGINE,
        "own_process = unsafe_in_process is not True and",
        "own_process = False and",
    ),
    "the process is guarded while a fork runs": (
        GUARD,
        "or bool(_ACTIVE)",
        "",
    ),
    "a fork's own process is guarded": (GUARD, "return _PROCESS_GUARDED or", "return"),
    "writes outside any session are blocked": (
        GUARD,
        'if effect != "read" and writes_forbidden():',
        "if False:",
    ),
    "hidden blocks are reported": (GUARD, "session._hidden_block = message", "pass"),
    "worker processes are refused": (
        GUARD,
        "            BaseProcess.start = _no_worker_processes",
        "            pass",
    ),
    "worker processes are refused after the fork too": (
        GUARD,
        "\n    BaseProcess.start = _no_worker_processes",
        "\n    pass",
    ),
    "async writes outside any session are blocked": (
        ENGINE,
        "refuse_write(span_name, label)\n                    return await",
        "writes_forbidden()\n                    return await",
    ),
    "a kept context cannot allow writes": (
        ENGINE,
        "and outer.replay_plan.allow_side_effects is not True\n    ):",
        "and False\n    ):",
    ),
    "a step number must be a number": (
        ENGINE,
        "if type(from_span) is int:",
        "if isinstance(from_span, int):",
    ),
    "Studio only accepts true or false": (
        STUDIO,
        "if type(allow_side_effects) is not bool:",
        "if False:",
    ),
    "a guarded session never writes": (ENGINE, "(own_guard or fork_guard", "(fork_guard"),
    "other sessions are blocked too": (
        ENGINE,
        "(own_guard or fork_guard.writes_forbidden())",
        "own_guard",
    ),
    "a nested fork cannot allow writes": (
        ENGINE,
        "        allow_side_effects = False\n",
        "        pass\n",
    ),
    "only True allows writes": (ENGINE, "if type(allow_side_effects) is not bool:", "if False:"),
    "a wrong label is rejected": (ENGINE, "if effect not in EFFECTS:", "if False:"),
    "a missing label is blocked": (
        ENGINE,
        '"unknown" if effect is None',
        '"read" if effect is None',
    ),
    "a bare step is blocked": (
        ENGINE,
        'effect: EffectKind = "unknown",',
        'effect: EffectKind = "read",',
    ),
}


def passes(change=None):
    """Run the tests on a copy of the source, with one change if given."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        skip = shutil.ignore_patterns("node_modules", "dist", "__pycache__", "*.egg-info")
        for part in ("src", "examples"):
            shutil.copytree(ROOT / part, root / part, ignore=skip)
        if (ROOT / "vitryc.json").is_file():
            shutil.copy2(ROOT / "vitryc.json", root / "vitryc.json")
        if change is not None:
            file, shipped, broken = change
            text = (root / file).read_text()
            if text.count(shipped) != 1:
                raise SystemExit(f"Update GUARDS: {shipped!r} is not in {file} exactly once")
            (root / file).write_text(text.replace(shipped, broken))
        # Import this copy as ``vitryc``, ahead of any installed one.
        (root / "import").mkdir()
        (root / "import/vitryc").symlink_to(root / "src/engine")
        env = {**os.environ, "PYTHONPATH": f"{root / 'import'}:{root}"}
        run = [sys.executable, "-B"]
        where = subprocess.run(
            [*run, "-c", "import vitryc.execution as e; print(e.__file__)"],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        if not where.startswith(str(root)):
            raise SystemExit(f"Tested the wrong copy: {where}")
        done = subprocess.run(
            [*run, "-m", "unittest", *TESTS], cwd=root, env=env, capture_output=True, timeout=300
        )
        return done.returncode == 0


def main():
    if not passes():
        raise SystemExit("The guard tests fail before any guard is removed")
    with ThreadPoolExecutor(4) as pool:
        missed = [n for n, ok in zip(GUARDS, pool.map(passes, GUARDS.values())) if ok]
    for name in GUARDS:
        print("MISSED" if name in missed else "caught", name)
    if missed:
        raise SystemExit("Some guards can be removed without failing a test")


if __name__ == "__main__":
    main()
