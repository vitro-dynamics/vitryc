"""Read-only causal contrast scorer for paired, label-preserving activation swaps."""

from typing import Any

from vitryc.adapters import _fields, _id

BASE = ("native", "identity", "full")


def _validate(panel, sites):
    if not isinstance(panel, list) or not 2 <= len(panel) <= 1024:
        raise ValueError("Supply 2–1024 distinct matched pairs per split")
    ids = set()
    for row in panel:
        _fields(row, "id", "role", "expected", "pattern", "decisions")
        name = _id(row["id"])
        if name in ids or row["role"] not in ("target", "control"):
            raise ValueError("Repeated pair or invalid role")
        ids.add(name)
        expected = _id(row["expected"])
        pattern = row["pattern"]
        required = 1 if row["role"] == "target" else 2
        if (
            not isinstance(pattern, list)
            or len(pattern) != 2
            or pattern.count(expected) != required
        ):
            raise ValueError("Expected one error per target pair and none on controls")
        for label in pattern:
            _id(label)
        d = row["decisions"]
        _fields(d, *BASE, *sites, *["except-" + s for s in sites])
        for pair in d.values():
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError("Each intervention needs two directions")
            for value in pair:
                _id(value)
        if d["native"] != d["identity"] or d["full"] != d["identity"][::-1]:
            raise ValueError("Identity or full-swap decision mismatch")
    if len({r["role"] for r in panel}) != 2:
        raise ValueError("Require both target and control pairs")
    return ids


def _score(rows, site):
    targets = [r for r in rows if r["role"] == "target"]
    missed = []
    exchanged = []
    broken = []
    complement = []
    moved = 0
    for row in rows:
        d = row["decisions"]
        name = row["id"]
        base = d["identity"]
        outside = d["except-" + site]
        if outside != base:
            complement.append(name)
        if row["role"] == "control":
            if any(p != [row["expected"]] * 2 for p in (base, d[site], outside)):
                broken.append(name)
        elif base != row["pattern"]:
            missed.append(name)
        else:
            moved += sum(a == b for a, b in zip(d[site], d["full"]))
            if d[site] == d["full"]:
                exchanged.append(name)
    sufficient = len(exchanged) == len(targets) and not broken
    return dict(
        target_pairs=len(targets),
        control_pairs=len(rows) - len(targets),
        baseline_not_reproduced=missed,
        exchanged_pairs=exchanged,
        exchanged_directions=moved,
        planned_directions=2 * len(targets),
        failed_controls=broken,
        complement_changes=complement,
        sufficient=sufficient,
        complement_inactive=not complement,
    )


def localize(study: dict[str, Any]) -> dict[str, Any]:
    """Score preselected sites; this cannot certify capture provenance or authorize a patch."""
    _fields(study, "format", "model", "revision", "contrast", "sites", "discovery", "replication")
    if study["format"] != "vitryc-exchange-v1":
        raise ValueError("Unsupported contrast format")
    for field in ("model", "revision", "contrast"):
        _id(study[field])
    sites = study["sites"]
    if not isinstance(sites, list) or not 1 <= len(sites) <= 64:
        raise ValueError("Expected 1–64 sites")
    if any(_id(s) in BASE or s.startswith("except-") for s in sites) or len(set(sites)) != len(
        sites
    ):
        raise ValueError("Reserved or repeated site")
    discovery, replication = study["discovery"], study["replication"]
    if _validate(discovery, sites) & _validate(replication, sites):
        raise ValueError("Overlapping pair IDs")
    findings = {}
    for site in sites:
        a, b = _score(discovery, site), _score(replication, site)
        status = "unresolved"
        if a["sufficient"] and b["sufficient"]:
            status = (
                "replicated_exchange"
                if a["complement_inactive"] and b["complement_inactive"]
                else "multiple_paths_possible"
            )
        findings[site] = dict(status=status, discovery=a, replication=b)
    return dict(
        format="vitryc-localization-v1",
        model=study["model"],
        revision=study["revision"],
        contrast=study["contrast"],
        sites=findings,
        scope="Paired decision exchange only; not a unique root cause, fix or deployment approval.",
    )
