import numpy as np
from helpers import bars
from elliott.pivots import extract_pivots, build_ladder
from elliott.rules import find_impulses
from elliott.synth import synth_path, mirror

UP = [100, 130, 115, 175, 150, 200, 170]   # 마지막 레그가 200 고점을 확정
THR = 0.05

def test_textbook_up_impulse_found_exactly_once():
    pivots = extract_pivots(synth_path(UP), THR)
    assert [p.i for p in pivots] == [0, 20, 40, 60, 80, 100, 120]
    hits = find_impulses(pivots)
    assert [h.start for h in hits] == [0]
    assert hits[0].result.ok and not hits[0].result.truncated_fifth

def test_mirrored_down_impulse_found_once():
    assert [h.start for h in find_impulses(extract_pivots(synth_path(mirror(UP)), THR))] == [0]

def test_scale_invariant():
    prices = [p * 600 for p in UP]
    assert [h.start for h in find_impulses(extract_pivots(synth_path(prices), THR))] == [0]

def test_provisional_tail_is_excluded_unless_requested():
    pivots = extract_pivots(synth_path(UP[:-1]), THR)     # 200 고점이 미확정
    assert pivots[-1].provisional
    assert find_impulses(pivots) == []
    assert [h.start for h in find_impulses(pivots, include_provisional=True)] == [0]

def test_rule_breaking_paths_produce_no_hits():
    for prices in ([100, 130, 95, 175, 150, 200, 170],
                   [100, 140, 120, 150, 142, 200, 170],
                   [100, 130, 115, 175, 125, 200, 170]):
        assert find_impulses(extract_pivots(synth_path(prices), THR)) == []

def test_every_hit_satisfies_the_three_hard_rules_independently():
    close = 100 * np.exp(np.cumsum(np.random.default_rng(11).normal(0, 0.01, 6000)))
    total = 0
    for level in build_ladder(bars(close), (0.02, 0.04, 0.08)):
        hits = find_impulses(level)
        assert hits == find_impulses(level)                # 결정론
        for h in hits:
            total += 1
            a = [p.price for p in h.pivots]
            s = 1 if h.pivots[0].kind == 'L' else -1
            lens = [abs(np.log(a[1] / a[0])), abs(np.log(a[3] / a[2])), abs(np.log(a[5] / a[4]))]
            assert s * a[2] >= s * a[0]
            assert lens[1] >= min(lens[0], lens[2])
            assert s * a[4] >= s * a[1]
    assert total > 0      # 0이면 길이나 seed를 늘려 검증이 비지 않게 한다
