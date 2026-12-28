"""Reviewer-side collector. Run from the checkout to inspect. Reads Git objects only."""

import os
import re
import subprocess
import time


def _git(repo, *args, ok=(0,)):
    result = subprocess.run(
        ["git", "--no-replace-objects", *args],
        cwd=repo,
        stdout=subprocess.PIPE,
        check=False,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    )
    if result.returncode not in ok:
        raise ValueError("Git observation failed; do not issue a complete receipt")
    return result


def observe(base, head, *, repo="."):
    def git(*args, ok=(0,)):
        return _git(repo, *args, ok=ok)

    if git("rev-parse", "--is-shallow-repository").stdout.strip() != b"false":
        raise ValueError("Git evidence requires a complete, non-shallow checkout")
    for oid in (base, head):
        if not isinstance(oid, str) or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", oid):
            raise ValueError("Use full lowercase Git commit IDs")
        if git("cat-file", "-t", oid).stdout.strip() != b"commit":
            raise ValueError("Expected a commit")
    ancestor = git("merge-base", "--is-ancestor", base, head, ok=(0, 1)).returncode == 0
    raw = git(
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--name-only",
        "-z",
        base,
        head,
        "--",
    ).stdout
    return {
        "source": "reviewer-git",
        "base": base,
        "head": head,
        # Read the object's field, not a trusted execution clock.
        "committer_at": int(git("show", "-s", "--format=%ct", head).stdout),
        "ancestor": ancestor,
        "complete": True,
        "paths": [s.decode("utf-8") for s in raw.split(b"\0") if s],
        "observed_at": int(time.time()),
    }
