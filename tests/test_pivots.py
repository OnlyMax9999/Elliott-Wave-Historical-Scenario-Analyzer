import numpy as np, pandas as pd, pytest
from helpers import bars
from elliott.pivots import extract_pivots, build_ladder, derive_scale

THR = 0.05

def test_alternates_and_marks_last_provisional():
    pv = extract_pivots(bars([100, 110, 104, 115, 100]), THR)
    assert [p.kind for p in pv] == ['L', 'H', 'L', 'H', 'L']
    assert [p.i for p in pv] == [0, 1, 2, 3, 4]
    assert [p.provisional for p in pv] == [False, False, False, False, True]

def test_reversal_equal_to_threshold_counts():
    thr = float(np.log(110.0) - np.log(100.0))
    assert [p.kind for p in extract_pivots(bars([100, 110, 100]), thr)] == ['L', 'H', 'L']
    assert extract_pivots(bars([100, 110, 100]), thr * 1.0001) == []

def _outside(open_, close):
    idx = pd.date_range('2020-01-01', periods=2, freq='15min', tz='UTC')
    return pd.DataFrame({'open': [100, open_], 'high': [100, 130], 'low': [100, 80],
                         'close': [100, close], 'volume': 1.0}, index=idx)

def test_outside_bar_order_follows_candle_color():
    green = extract_pivots(_outside(90, 125), 0.15)   # close >= open: 저가 먼저
    red = extract_pivots(_outside(125, 90), 0.15)     # 고가 먼저
    assert [p.kind for p in green] == ['H', 'L', 'H']
    assert [p.kind for p in red] == ['L', 'H', 'L']

def test_missing_bars_do_not_change_pivots():
    df = bars([100, 101, 110, 104, 103, 115, 100])
    gapped = df.drop(df.index[[1, 3]])
    a, b = extract_pivots(df, THR), extract_pivots(gapped, THR)
    assert [(p.kind, p.price) for p in a] == [(p.kind, p.price) for p in b]

def test_scale_invariance():
    close = 100 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.02, 500)))
    a = extract_pivots(bars(close), THR)
    b = extract_pivots(bars(close * 600), THR)
    assert [(p.i, p.kind) for p in a] == [(p.i, p.kind) for p in b]

def test_ladder_levels_are_nested_subsets():
    close = 100 * np.exp(np.cumsum(np.random.default_rng(7).normal(0, 0.01, 3000)))
    thrs = (0.02, 0.05, 0.1)
    ladder = build_ladder(bars(close), thrs)
    for fine, coarse in zip(ladder, ladder[1:]):
        assert {(p.i, p.kind) for p in coarse} <= {(p.i, p.kind) for p in fine}
        assert len(coarse) <= len(fine)
    for level, thr in zip(ladder, thrs):
        kinds = [p.kind for p in level]
        assert all(a != b for a, b in zip(kinds, kinds[1:]))
        assert all(abs(b.log_price - a.log_price) >= thr for a, b in zip(level, level[1:]))

def test_ladder_requires_ascending_thresholds():
    with pytest.raises(ValueError):
        build_ladder(bars([100, 110, 100]), (0.05, 0.05))

@pytest.mark.parametrize('thr', [0, -0.05, float('nan'), float('inf')])
def test_threshold_must_be_positive_and_finite(thr):
    with pytest.raises(ValueError):
        extract_pivots(bars([100, 110, 100]), thr)
    with pytest.raises(ValueError):
        derive_scale(extract_pivots(bars([100, 110, 100]), 0.05), thr)
