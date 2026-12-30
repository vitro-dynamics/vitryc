"""Separate trusted evidence availability from an experimental activation readout."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum, isfinite
from typing import Literal

from vitryc.observation.binding import check_binding, mask_missing

__all__ = ["check_binding", "mask_missing", "MissingAxis"]


@dataclass(frozen=True)
class MissingAxis:
    """Research-only nearest-centroid readout for one checkpoint, layer and position.

    Fit once from independently labelled controls. No model verdict or answer key
    is needed at inference. A score is not proof that any record is available.
    """

    direction: tuple[float, ...]
    midpoint: tuple[float, ...]

    @classmethod
    def fit(
        cls, hidden: Sequence[Sequence[float]], visible: Sequence[Sequence[float]]
    ) -> MissingAxis:
        def center(rows: Sequence[Sequence[float]]) -> list[float]:
            if not rows or not rows[0]:
                raise ValueError("Both classes require nonempty states")
            return [fsum(col) / len(rows) for col in zip(*rows, strict=True)]

        h, v = center(hidden), center(visible)
        if len(h) != len(v) or not all(map(isfinite, h + v)):
            raise ValueError("Expected aligned finite centroids")
        return cls(tuple(a - b for a, b in zip(h, v)), tuple((a + b) / 2 for a, b in zip(h, v)))

    def detect(self, state: Sequence[float]) -> Literal["visible", "hidden", "tie"]:
        score = fsum(
            (x - m) * d for x, m, d in zip(state, self.midpoint, self.direction, strict=True)
        )
        if not isfinite(score):
            raise ValueError("Nonfinite state projection")
        return "hidden" if score > 0 else "visible" if score < 0 else "tie"

    def abstain(self, proposal: str, state: Sequence[float]) -> str:
        """Can only withhold, never convert one substantive verdict into another."""
        return proposal if self.detect(state) == "visible" else "unknown"
