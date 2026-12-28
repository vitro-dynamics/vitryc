"""Compatibility wrappers for the original studies' synthetic observation times."""

from typing import Optional

from vitryc import Vitryc, review as sdk


def prepare(
    client: Vitryc,
    request: sdk.Request,
    registry: Optional[sdk.Report],
    archive: Optional[sdk.Report],
    *,
    run: str,
    pin: str,
    domain: sdk.Domain,
    claim: str,
) -> sdk.Preparation:
    return sdk.prepare(
        client,
        request,
        registry,
        archive,
        run=run,
        pin=pin,
        at=10,
        known=12,
        domain=domain,
        claim=claim,
    )


def review(
    client: Vitryc,
    request: sdk.Request,
    registry: Optional[sdk.Report],
    archive: Optional[sdk.Report],
    *,
    run: str,
    pin: str,
    domain: sdk.Domain,
    claim: str,
    checker: Optional[sdk.Checker] = None,
) -> sdk.ReviewResult:
    return sdk.review(
        client,
        request,
        registry,
        archive,
        run=run,
        pin=pin,
        at=10,
        known=12,
        domain=domain,
        claim=claim,
        checker=checker,
    )
