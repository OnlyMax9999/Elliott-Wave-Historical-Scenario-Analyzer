import pytest
from helpers import PATHS, ladder, pv
from elliott.parser import ParseParams, parse

P = ParseParams(k=10)


def test_level0_single_leg_cells_are_legs():
    chart = parse(ladder(*PATHS['basic']), P)
    assert len(chart.ladder[0]) == 6                        # provisional 꼬리 제외
    for u in range(5):
        (w,) = chart.interpretations(0, u, u + 1)
        assert (w.pattern, w.level, w.children) == ('leg', 0, ())
        assert (w.start, w.end) == (chart.ladder[0][u], chart.ladder[0][u + 1])
    assert chart.interpretations(0, 0, 2) == ()             # 짝수 레그 구간은 칸이 없다


def test_include_provisional_keeps_the_tail():
    chart = parse(ladder(*PATHS['basic']), ParseParams(k=10, include_provisional=True))
    assert len(chart.ladder[0]) == 7


@pytest.mark.parametrize('lad', [
    [], [[]], [[pv(0, 100, 'L')]],
    [[pv(0, 100, 'L'), pv(10, 130, 'H', provisional=True)]],
    [[pv(0, 100, 'L', provisional=True), pv(10, 130, 'H', provisional=True)]],
])
def test_empty_or_tiny_ladders_give_empty_charts_without_error(lad):
    chart = parse(lad, P)
    assert list(chart.all_waves()) == []


@pytest.mark.parametrize('kw', [dict(k=0), dict(k=10, sibling_ratio=0.5), dict(k=10, max_legs=0),
                                dict(k=10, tol=-0.1), dict(k=10, tol=float('nan'))])
def test_params_are_validated(kw):
    with pytest.raises(ValueError):
        ParseParams(**kw)


def test_zigzag_is_parsed_with_three_leg_children():
    chart = parse(ladder(*PATHS['zigzag']), P)
    (w,) = chart.interpretations(0, 0, 3)
    assert w.pattern == 'zigzag' and w.level == 0 and not w.truncated_c
    assert [c.pattern for c in w.children] == ['leg'] * 3


def test_truncated_c_is_flagged_but_kept():
    (w,) = parse(ladder(*PATHS['zz_trunc']), P).interpretations(0, 0, 3)
    assert w.pattern == 'zigzag' and w.truncated_c


def test_waveB_beyond_A_start_gives_no_zigzag():
    prices = [100, 140, 95, 165, 140]                       # B가 A 시작점 아래로
    assert parse(ladder(prices, (0.05,)), P).interpretations(0, 0, 3) == ()


def test_a_single_leg_is_never_read_as_zigzag_or_impulse():
    chart = parse(ladder(*PATHS['zigzag']), P)
    assert [w.pattern for w in chart.interpretations(0, 0, 1)] == ['leg']
