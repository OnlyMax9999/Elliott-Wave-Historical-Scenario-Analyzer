import pytest
from helpers import pv, seq
from elliott.rules import check_impulse
from elliott.synth import mirror

CASES = [
    ([100, 130, 115, 175, 150, 200], (), False),
    ([100, 130, 100, 175, 150, 200], (), False),                 # 2파가 정확히 시작점
    ([100, 130, 95, 175, 150, 200], ('wave2_retrace',), False),
    ([100, 140, 120, 150, 145, 200], ('wave3_shortest',), False),
    ([100, 130, 115, 175, 125, 200], ('wave4_overlap',), False),
    ([100, 130, 115, 175, 130, 200], (), False),                 # 4파가 1파 끝에 정확히 닿음
    ([100, 130, 115, 175, 150, 170], (), True),                  # 5파 절단
]

@pytest.mark.parametrize('prices,violated,truncated', CASES)
def test_up_and_mirrored_down_give_same_result(prices, violated, truncated):
    up = check_impulse(seq(prices, 'L'))
    down = check_impulse(seq(mirror(prices), 'H'))
    for r in (up, down):
        assert r.violated == violated and r.truncated_fifth == truncated
        assert r.ok == (violated == ())

def test_equal_leg_lengths_pass_with_tolerance():
    assert check_impulse(seq([100, 200, 150, 300, 250, 500]), tol=1e-9).ok

def test_tolerance_forgives_small_wave2_breach():
    prices = [100, 130, 99.5, 175, 150, 200]
    assert check_impulse(seq(prices)).violated == ('wave2_retrace',)
    assert check_impulse(seq(prices), tol=0.01).ok

def test_non_alternating_or_wrong_direction_fails_alternation():
    same_kind = [pv(k, p, 'L') for k, p in enumerate([100, 130, 115, 175, 150, 200])]
    assert check_impulse(same_kind).violated == ('alternation',)
    assert check_impulse(seq([100, 90, 95, 120, 110, 130])).violated == ('alternation',)

def test_requires_six_pivots():
    with pytest.raises(ValueError):
        check_impulse(seq([100, 130, 115]))
