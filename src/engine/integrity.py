"""Compatibility imports. New code can use vitryc.authorization.integrity."""

from vitryc.authorization.integrity import (
    RULE,
    SUCCESS,
    ONCE,
    LABELS,
    capture,
    conjunction,
    pair,
    verify_pair,
)

__all__ = ["RULE", "SUCCESS", "ONCE", "LABELS", "capture", "conjunction", "pair", "verify_pair"]
