"""Explicit read-only GitHub.com Actions collection. No token storage or remote execution."""

from dataclasses import replace
from http.client import HTTPSConnection, HTTPException
import os
import time

from vitryc.adapters import document
from vitryc.integrations.connectors import GitHubRun


def collect(repository, head, workflow, run_id, attempt, *, public=False):
    """Fetch one explicitly selected attempt. Normalize before returning to the caller."""
    selection = GitHubRun(repository, head, workflow, run_id, attempt, 0)
    selection.validate_selection()
    token = "" if public else os.environ.get("GH_TOKEN", "")
    if not public and (
        not token
        or not token.isascii()
        or not token.isprintable()
        or any(ch.isspace() for ch in token)
    ):
        raise ValueError("Set GH_TOKEN for a GitHub Actions read-only request")
    conn = HTTPSConnection("api.github.com", timeout=15)
    try:
        conn.request(
            "GET",
            f"/repos/{repository}/actions/runs/{run_id}/attempts/{attempt}",
            headers={
                "Accept": "application/vnd.github+json",
                **({"Authorization": "Bearer " + token} if not public else {}),
                "User-Agent": "vitryc",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(
                f"GitHub Actions returned HTTP {response.status}; no evidence collected"
            )
        raw = response.read(2_097_153)
    except (HTTPException, OSError):
        raise ValueError("Could not read GitHub Actions; no evidence collected") from None
    finally:
        conn.close()
    if len(raw) > 2_097_152:
        raise ValueError("GitHub Actions response exceeded 2 MiB")
    try:
        trace = replace(selection, known=int(time.time())).normalize(document(raw))
    except (ValueError, RecursionError):
        raise ValueError("Invalid GitHub Actions response; no evidence collected") from None
    if not trace["events"]:
        raise ValueError(
            "GitHub Actions response did not match the selected workflow, head or attempt"
        )
    return trace
