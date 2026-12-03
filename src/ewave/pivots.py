"""Zigzag swing pivot detection over OHLC bars.

A swing pivot is a local extreme that is confirmed once price has reversed
away from it by at least ``threshold``. Highs are taken from each bar's
``high`` and lows from each bar's ``low``, so wicks count.

The detector is causal: every confirmed pivot records ``confirmed_at``, the
first bar at which the reversal was known. Code that replays history (for
example, scoring wave counts as of a past date) should only use pivots whose
``confirmed_at`` is at or before that date, which avoids look-ahead bias.

Pivots always alternate high, low, high, ... and each leg between two
consecutive confirmed pivots moves at least ``threshold``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Any, Literal, Sequence

ThresholdMode = Literal["percent", "absolute"]


class PivotKind(str, Enum):
    HIGH = "high"
    LOW = "low"


@dataclass(frozen=True)
class Pivot:
    """A swing extreme.

    Attributes:
        index: Position of the bar that made the extreme.
        price: The bar's high (for HIGH pivots) or low (for LOW pivots).
        kind: HIGH or LOW.
        confirmed_at: Position of the bar where the reversal reached the
            threshold, or ``None`` for the trailing, still-forming pivot.
        label: Optional label for the bar (e.g. a timestamp), filled in by
            :func:`detect_pivots_ohlc`.
    """

    index: int
    price: float
    kind: PivotKind
    confirmed_at: int | None
    label: Any = None

    @property
    def confirmed(self) -> bool:
        return self.confirmed_at is not None


def _reversed_enough(
    extreme: float, price: float, threshold: float, mode: ThresholdMode
) -> bool:
    """True if moving from ``extreme`` to ``price`` covers the threshold.

    In percent mode the move is measured against the lower of the two prices,
    so the rule is symmetric: a swing from 100 to 110 and one from 110 to 100
    both count as 10%. This guarantees that price can never undercut a
    confirmed low (or overshoot a confirmed high) without first confirming
    the opposite pivot.
    """
    move = abs(price - extreme)
    if mode == "absolute":
        return move >= threshold
    return move >= threshold * min(extreme, price)


def _validate(
    highs: Sequence[float],
    lows: Sequence[float],
    threshold: float,
    mode: str,
) -> None:
    if len(highs) != len(lows):
        raise ValueError(
            f"highs and lows must have the same length ({len(highs)} != {len(lows)})"
        )
    if mode not in ("percent", "absolute"):
        raise ValueError(f"mode must be 'percent' or 'absolute', got {mode!r}")
    if not (isinstance(threshold, (int, float)) and math.isfinite(threshold)):
        raise ValueError(f"threshold must be a finite number, got {threshold!r}")
    if threshold <= 0:
        raise ValueError(f"threshold must be positive, got {threshold!r}")
    for i, (h, lo) in enumerate(zip(highs, lows)):
        if not (math.isfinite(h) and math.isfinite(lo)):
            raise ValueError(f"bar {i} has a non-finite high or low ({h}, {lo})")
        if h < lo:
            raise ValueError(f"bar {i} has high < low ({h} < {lo})")
        if mode == "percent" and lo <= 0:
            raise ValueError(
                f"bar {i} has a non-positive low ({lo}); use mode='absolute'"
            )


def detect_pivots(
    highs: Sequence[float],
    lows: Sequence[float],
    threshold: float,
    mode: ThresholdMode = "percent",
    include_last: bool = True,
) -> list[Pivot]:
    """Detect zigzag swing pivots.

    Args:
        highs: Bar highs.
        lows: Bar lows, same length as ``highs``.
        threshold: Minimum reversal to confirm a pivot. When
            ``mode='percent'`` it is a fraction (``0.05`` is 5%) of the lower
            of the two prices in the swing, so a high at 105 is confirmed by a
            drop to 100, and a low at 100 by a rally to 105. When
            ``mode='absolute'`` it is a price distance.
        mode: ``'percent'`` or ``'absolute'``.
        include_last: Append the trailing, unconfirmed extreme (with
            ``confirmed_at=None``) once a direction has been established.

    Returns:
        Pivots in bar order, alternating between HIGH and LOW.

    Within a single bar the order of the high and the low is unknown. When a
    bar both extends the current swing and reverses from it, the detector
    treats it as an extension only, so a high and a low pivot never share a
    bar and no pivot is confirmed on the bar that made it.
    """
    _validate(highs, lows, threshold, mode)
    n = len(highs)
    pivots: list[Pivot] = []
    if n == 0:
        return pivots

    # Phase 1: no direction yet. Track the running max and min until price
    # moves away from one of them by the threshold.
    hi_idx, hi_px = 0, float(highs[0])
    lo_idx, lo_px = 0, float(lows[0])
    direction: PivotKind | None = None  # kind of the swing being tracked
    start = n

    for i in range(1, n):
        h, lo = float(highs[i]), float(lows[i])
        new_high = h > hi_px
        new_low = lo < lo_px
        if new_high:
            hi_idx, hi_px = i, h
        if new_low:
            lo_idx, lo_px = i, lo
        # A rally from the low that made it before this bar confirms the low.
        up = not new_low and lo_idx < hi_idx and _reversed_enough(lo_px, hi_px, threshold, mode)
        # A drop from the high that made it before this bar confirms the high.
        down = not new_high and hi_idx < lo_idx and _reversed_enough(hi_px, lo_px, threshold, mode)
        if up:
            pivots.append(Pivot(lo_idx, lo_px, PivotKind.LOW, i))
            direction = PivotKind.HIGH
            cand_idx, cand_px = hi_idx, hi_px
            start = i + 1
            break
        if down:
            pivots.append(Pivot(hi_idx, hi_px, PivotKind.HIGH, i))
            direction = PivotKind.LOW
            cand_idx, cand_px = lo_idx, lo_px
            start = i + 1
            break

    if direction is None:
        return pivots

    # Phase 2: follow the swing. ``cand`` is the extreme of the current leg.
    for i in range(start, n):
        h, lo = float(highs[i]), float(lows[i])
        if direction is PivotKind.HIGH:
            if h > cand_px:
                cand_idx, cand_px = i, h
            elif _reversed_enough(cand_px, lo, threshold, mode):
                pivots.append(Pivot(cand_idx, cand_px, PivotKind.HIGH, i))
                direction = PivotKind.LOW
                cand_idx, cand_px = i, lo
        else:
            if lo < cand_px:
                cand_idx, cand_px = i, lo
            elif _reversed_enough(cand_px, h, threshold, mode):
                pivots.append(Pivot(cand_idx, cand_px, PivotKind.LOW, i))
                direction = PivotKind.HIGH
                cand_idx, cand_px = i, h

    if include_last:
        pivots.append(Pivot(cand_idx, cand_px, direction, None))
    return pivots


def detect_pivots_ohlc(
    data: Any,
    threshold: float,
    mode: ThresholdMode = "percent",
    include_last: bool = True,
    high_col: str = "high",
    low_col: str = "low",
) -> list[Pivot]:
    """Detect pivots on a table of OHLC bars.

    ``data`` can be a pandas DataFrame (its index becomes each pivot's
    ``label``), a mapping of column name to sequence, or a sequence of
    mappings with ``high`` and ``low`` keys. Column lookup ignores case.
    """
    labels: Sequence[Any] | None = None

    if hasattr(data, "columns") and hasattr(data, "index"):  # pandas-like
        cols = {str(c).lower(): c for c in data.columns}
        highs = [float(x) for x in data[_find(cols, high_col)]]
        lows = [float(x) for x in data[_find(cols, low_col)]]
        labels = list(data.index)
    elif hasattr(data, "keys"):  # mapping of columns
        cols = {str(c).lower(): c for c in data.keys()}
        highs = [float(x) for x in data[_find(cols, high_col)]]
        lows = [float(x) for x in data[_find(cols, low_col)]]
    else:  # sequence of row mappings
        rows = list(data)
        if rows:
            cols = {str(c).lower(): c for c in rows[0].keys()}
            hk, lk = _find(cols, high_col), _find(cols, low_col)
        highs = [float(r[hk]) for r in rows] if rows else []
        lows = [float(r[lk]) for r in rows] if rows else []

    pivots = detect_pivots(highs, lows, threshold, mode, include_last)
    if labels is None:
        return pivots
    return [
        Pivot(p.index, p.price, p.kind, p.confirmed_at, labels[p.index])
        for p in pivots
    ]


def _find(cols: dict[str, Any], name: str) -> Any:
    try:
        return cols[name.lower()]
    except KeyError:
        raise KeyError(f"column {name!r} not found; have {sorted(cols)}") from None
