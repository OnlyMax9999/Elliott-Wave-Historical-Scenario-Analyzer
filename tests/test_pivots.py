import random

import pytest

from ewave import Pivot, PivotKind, detect_pivots, detect_pivots_ohlc

H, L = PivotKind.HIGH, PivotKind.LOW


def path(waypoints, steps=10):
    """Linear close path through ``waypoints``, ``steps`` bars per leg."""
    closes = []
    for a, b in zip(waypoints, waypoints[1:]):
        closes.extend(a + (b - a) * k / steps for k in range(steps))
    closes.append(waypoints[-1])
    return closes


def bars(closes, spread=0.0):
    return [c + spread for c in closes], [c - spread for c in closes]


def summary(pivots):
    return [(p.index, round(p.price, 6), p.kind, p.confirmed) for p in pivots]


# --- basic shapes -----------------------------------------------------------


def test_empty_and_single_bar():
    assert detect_pivots([], [], 0.05) == []
    assert detect_pivots([10.0], [9.0], 0.05) == []


def test_flat_series_has_no_pivots():
    highs, lows = bars([100.0] * 50, spread=0.5)
    assert detect_pivots(highs, lows, 0.05) == []


def test_noise_below_threshold_has_no_pivots():
    closes = [100 + (1 if i % 2 else -1) for i in range(100)]  # +/-1% chop
    highs, lows = bars(closes)
    assert detect_pivots(highs, lows, 0.05) == []


def test_monotonic_rise_gives_confirmed_start_low_and_open_high():
    highs, lows = bars(path([100, 150], steps=50))
    pivots = detect_pivots(highs, lows, 0.05)
    assert summary(pivots) == [(0, 100.0, L, True), (50, 150.0, H, False)]
    # Price rises 1 per bar, so 5% above 100 (105) is first reached at bar 5.
    assert pivots[0].confirmed_at == 5


def test_monotonic_fall_gives_confirmed_start_high_and_open_low():
    highs, lows = bars(path([200, 100], steps=50))
    pivots = detect_pivots(highs, lows, 0.05)
    assert summary(pivots) == [(0, 200.0, H, True), (50, 100.0, L, False)]


def test_zigzag_waypoints_are_recovered_exactly():
    waypoints = [100, 120, 90, 130, 80, 110]
    highs, lows = bars(path(waypoints, steps=10))
    pivots = detect_pivots(highs, lows, 0.05)
    assert summary(pivots) == [
        (0, 100.0, L, True),
        (10, 120.0, H, True),
        (20, 90.0, L, True),
        (30, 130.0, H, True),
        (40, 80.0, L, True),
        (50, 110.0, H, False),
    ]


def test_include_last_false_drops_trailing_pivot():
    highs, lows = bars(path([100, 120, 90, 130], steps=10))
    pivots = detect_pivots(highs, lows, 0.05, include_last=False)
    assert all(p.confirmed for p in pivots)
    assert [p.index for p in pivots] == [0, 10, 20]


def test_small_retracement_is_ignored():
    # 100 -> 120, dip to 117 (2.5%), then on to 140, then a real drop.
    highs, lows = bars(path([100, 120, 117, 140, 120], steps=10))
    pivots = detect_pivots(highs, lows, 0.05)
    assert summary(pivots) == [
        (0, 100.0, L, True),
        (30, 140.0, H, True),
        (40, 120.0, L, False),
    ]


def test_percent_threshold_is_symmetric_and_inclusive():
    # 100 -> 110 is +10%; 110 -> 100 is also counted as 10% (measured
    # against the lower price). 101 is not enough to confirm the high.
    highs, lows = bars([100, 105, 110, 105, 101, 100, 105, 110])
    pivots = detect_pivots(highs, lows, 0.10)
    assert summary(pivots) == [
        (0, 100.0, L, True),
        (2, 110.0, H, True),
        (5, 100.0, L, True),
        (7, 110.0, H, False),
    ]
    assert [p.confirmed_at for p in pivots] == [2, 5, 7, None]


def test_confirmed_low_is_never_undercut():
    # Rally exactly 5% off 100, then sag to 99.9: an asymmetric rule would
    # call that only a 4.86% drop from 105 and leave the 100 low undercut.
    highs, lows = bars([100, 105, 102, 99.9, 99.5])
    pivots = detect_pivots(highs, lows, 0.05)
    assert summary(pivots) == [
        (0, 100.0, L, True),
        (1, 105.0, H, True),
        (4, 99.5, L, False),
    ]


def test_uses_wicks_not_closes():
    # Closes stay inside a 2% band, but one bar spikes high and the next low.
    highs = [101, 101, 115, 101, 101, 101]
    lows = [99, 99, 99, 85, 99, 99]
    pivots = detect_pivots(highs, lows, 0.10)
    assert summary(pivots)[:2] == [(0, 99.0, L, True), (2, 115.0, H, True)]
    assert pivots[2].index == 3 and pivots[2].price == 85


def test_absolute_mode():
    highs, lows = bars(path([10, 13, 11, 14], steps=4))
    # A 2-point reversal confirms; the 13 -> 11 leg is exactly 2.
    pivots = detect_pivots(highs, lows, 2.0, mode="absolute")
    assert summary(pivots) == [
        (0, 10.0, L, True),
        (4, 13.0, H, True),
        (8, 11.0, L, True),
        (12, 14.0, H, False),
    ]
    # With a 2.5-point threshold the 13 -> 11 dip is noise.
    pivots = detect_pivots(highs, lows, 2.5, mode="absolute")
    assert summary(pivots) == [(0, 10.0, L, True), (12, 14.0, H, False)]


def test_outside_bar_extends_rather_than_reverses():
    # Bar 2 makes a new high (130) and also trades 10% below the prior high
    # (120). Intrabar order is unknown, so it is treated as an extension.
    highs = [100, 120, 130, 129, 110]
    lows = [95, 115, 100, 125, 105]
    pivots = detect_pivots(highs, lows, 0.10)
    assert summary(pivots) == [
        (0, 95.0, L, True),
        (2, 130.0, H, True),
        (4, 105.0, L, False),
    ]
    assert pivots[1].confirmed_at == 4


def test_equal_highs_keep_the_first():
    highs = [100, 120, 120, 120, 100]
    lows = [100, 120, 120, 120, 100]
    pivots = detect_pivots(highs, lows, 0.10)
    assert pivots[1].kind is H and pivots[1].index == 1


# --- invariants on random walks --------------------------------------------


def random_walk(seed, n=2000):
    rng = random.Random(seed)
    price = 100.0
    highs, lows = [], []
    for _ in range(n):
        o = price
        price *= 1 + rng.gauss(0, 0.01)
        highs.append(max(o, price) * (1 + abs(rng.gauss(0, 0.003))))
        lows.append(min(o, price) * (1 - abs(rng.gauss(0, 0.003))))
    return highs, lows


@pytest.mark.parametrize("seed", range(10))
@pytest.mark.parametrize("threshold", [0.02, 0.05, 0.10])
def test_random_walk_invariants(seed, threshold):
    highs, lows = random_walk(seed)
    pivots = detect_pivots(highs, lows, threshold)
    assert len(pivots) >= 2

    for a, b in zip(pivots, pivots[1:]):
        # Alternating kinds, strictly increasing bars.
        assert a.kind is not b.kind
        assert a.index < b.index
        # Every confirmed leg covers the threshold.
        if a.confirmed:
            assert abs(b.price - a.price) >= threshold * min(a.price, b.price) - 1e-9

    for p in pivots:
        # Prices come from the right side of the bar.
        assert p.price == (highs[p.index] if p.kind is H else lows[p.index])
        if p.confirmed:
            assert p.confirmed_at > p.index

    # Each pivot is the extreme of the bars strictly between its neighbours.
    # A neighbour's own bar is excluded: a wide bar that makes a low can also
    # print a higher high, but only one of the two can be a pivot.
    for prev, p, nxt in zip(pivots, pivots[1:], pivots[2:]):
        seg = range(prev.index + 1, nxt.index)
        if p.kind is H:
            assert p.price == max(highs[i] for i in seg)
        else:
            assert p.price == min(lows[i] for i in seg)

    # Only the last pivot may be unconfirmed.
    assert all(p.confirmed for p in pivots[:-1])
    assert not pivots[-1].confirmed


@pytest.mark.parametrize("seed", range(5))
def test_no_lookahead(seed):
    """Pivots confirmed by bar k are the same whether or not later bars exist."""
    highs, lows = random_walk(seed, n=600)
    full = detect_pivots(highs, lows, 0.03, include_last=False)
    for k in range(1, len(highs) + 1, 7):
        prefix = detect_pivots(highs[:k], lows[:k], 0.03, include_last=False)
        assert prefix == [p for p in full if p.confirmed_at < k]


# --- validation -------------------------------------------------------------


@pytest.mark.parametrize(
    "highs, lows, threshold, mode, match",
    [
        ([1, 2], [1], 0.1, "percent", "same length"),
        ([1, 2], [1, 1], 0, "percent", "positive"),
        ([1, 2], [1, 1], -0.1, "percent", "positive"),
        ([1, 2], [1, 1], float("nan"), "percent", "finite"),
        ([1, 2], [1, 1], 0.1, "log", "mode"),
        ([1, 0.5], [1, 1], 0.1, "percent", "high < low"),
        ([1, float("nan")], [1, 1], 0.1, "percent", "non-finite"),
        ([1, 1], [0, 1], 0.1, "percent", "non-positive"),
    ],
)
def test_validation(highs, lows, threshold, mode, match):
    with pytest.raises(ValueError, match=match):
        detect_pivots(highs, lows, threshold, mode=mode)


def test_absolute_mode_allows_non_positive_prices():
    highs, lows = bars(path([-5, 5, -5], steps=5))
    pivots = detect_pivots(highs, lows, 3, mode="absolute")
    assert [(p.index, p.kind) for p in pivots] == [(0, L), (5, H), (10, L)]


# --- table inputs -----------------------------------------------------------


def test_ohlc_from_dataframe_labels_pivots_with_index():
    pd = pytest.importorskip("pandas")
    closes = path([100, 120, 90], steps=5)
    idx = pd.date_range("2024-01-01", periods=len(closes), freq="D")
    df = pd.DataFrame(
        {"Open": closes, "High": closes, "Low": closes, "Close": closes}, index=idx
    )
    pivots = detect_pivots_ohlc(df, 0.05)
    assert [p.label for p in pivots] == [idx[0], idx[5], idx[10]]
    assert [p.kind for p in pivots] == [L, H, L]


def test_ohlc_from_mapping_and_rows():
    closes = path([100, 120, 90], steps=5)
    as_cols = {"high": closes, "low": closes}
    as_rows = [{"high": c, "low": c, "close": c} for c in closes]
    expected = detect_pivots(closes, closes, 0.05)
    assert detect_pivots_ohlc(as_cols, 0.05) == expected
    assert detect_pivots_ohlc(as_rows, 0.05) == expected
    assert detect_pivots_ohlc([], 0.05) == []


def test_ohlc_missing_column():
    with pytest.raises(KeyError, match="high"):
        detect_pivots_ohlc({"low": [1, 2]}, 0.05)


def test_pivot_is_hashable_value_object():
    p = Pivot(3, 10.0, H, 5)
    assert p == Pivot(3, 10.0, H, 5)
    assert {p} == {Pivot(3, 10.0, H, 5)}
