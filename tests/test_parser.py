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
