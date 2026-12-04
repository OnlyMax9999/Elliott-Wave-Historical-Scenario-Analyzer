import pytest
from helpers import PATHS, ladder, pv
from elliott.parser import DEFAULT_PARSE_PARAMS, ParseParams, parse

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


from elliott.synth import mirror


def test_basic_impulse_is_parsed_exactly_once():
    (w,) = parse(ladder(*PATHS['basic']), P).interpretations(0, 0, 5)
    assert w.pattern == 'impulse' and (w.start.i, w.end.i, w.level) == (0, 100, 0)
    assert [c.pattern for c in w.children] == ['leg'] * 5 and not w.truncated_fifth


def test_impulse_with_zigzag_wave2_at_the_same_level():
    ws = parse(ladder(*PATHS['w2zz']), P).interpretations(0, 0, 7)
    imp = [w for w in ws if w.pattern == 'impulse']
    assert len(imp) == 1
    assert [c.pattern for c in imp[0].children] == ['leg', 'zigzag', 'leg', 'leg', 'leg']


def test_rule_breaking_paths_give_no_impulse():
    for prices in ([100, 130, 95, 175, 150, 200, 170], [100, 140, 120, 150, 142, 200, 170],
                   [100, 130, 115, 175, 125, 200, 170]):
        ws = parse(ladder(prices, (0.05,)), P).interpretations(0, 0, 5)
        assert all(w.pattern != 'impulse' for w in ws)


def test_truncated_fifth_is_flagged():
    prices = [100, 130, 115, 175, 150, 170, 140]            # 5파가 3파 끝에 못 미침
    ws = parse(ladder(prices, (0.05,)), P).interpretations(0, 0, 5)
    (w,) = [w for w in ws if w.pattern == 'impulse']
    assert w.truncated_fifth


def test_tol_is_applied_to_hard_rules():
    prices = [100, 130, 99.5, 175, 150, 200, 170]           # 2파가 시작점을 약간 넘음
    assert not any(w.pattern == 'impulse' for w in parse(ladder(prices, (0.05,)), P).interpretations(0, 0, 5))
    chart = parse(ladder(prices, (0.05,)), ParseParams(k=10, tol=0.01))
    assert any(w.pattern == 'impulse' for w in chart.interpretations(0, 0, 5))


@pytest.mark.parametrize('f', [mirror, lambda p: [x * 600 for x in p]])
def test_basic_impulse_is_mirror_and_scale_invariant(f):
    prices, thr = PATHS['basic']
    (w,) = parse(ladder(f(prices), thr), P).interpretations(0, 0, 5)
    assert w.pattern == 'impulse' and [c.pattern for c in w.children] == ['leg'] * 5


def test_coarse_leg_decomposes_into_a_finer_impulse():
    chart = parse(ladder(*PATHS['nested']), ParseParams(k=50))
    assert [p.i // 20 for p in chart.ladder[1]] == [0, 1, 2, 7, 8, 9]
    ws = chart.interpretations(1, 2, 3)                    # 125 -> 240
    assert sorted(w.pattern for w in ws) == ['impulse', 'leg']
    assert {w.level for w in ws if w.pattern == 'impulse'} == {0}


def test_two_level_nested_impulse_wave3_is_a_lower_level_impulse():
    chart = parse(ladder(*PATHS['nested']), ParseParams(k=50))
    nested = [w for w in chart.interpretations(1, 0, 5)
              if w.pattern == 'impulse' and w.children[2].pattern == 'impulse']
    assert len(nested) == 1
    w = nested[0]
    assert w.level == 1 and w.children[2].level == 0
    assert [c.pattern for c in w.children[2].children] == ['leg'] * 5
    assert w.children[2].start.price == pytest.approx(125) and w.children[2].end.price == pytest.approx(240)


def test_decomposition_never_adds_duplicate_legs():
    chart = parse(ladder(*PATHS['nested']), ParseParams(k=50))
    assert [w.pattern for w in chart.interpretations(1, 0, 1)] == ['leg']


def test_pivots_sharing_a_bar_index_are_matched_by_kind():
    # 같은 봉(i=10)의 고가 130과 저가 115가 모두 피벗이다. 레벨 1은 H(i=10)에서 시작한다.
    fine = [pv(0, 100, 'L'), pv(10, 130, 'H'), pv(10, 115, 'L'), pv(20, 125, 'H'), pv(30, 105, 'L'), pv(40, 140, 'H')]
    chart = parse([fine, [fine[1], fine[4]]], P)
    ws = chart.interpretations(1, 0, 1)                    # 130(H, i=10) -> 105(L, i=30)
    assert sorted(w.pattern for w in ws) == ['leg', 'zigzag']
    zz = next(w for w in ws if w.pattern == 'zigzag')
    assert zz.start is fine[1] and zz.children[0].end is fine[2]   # i만으로 찾았다면 L(i=10)과 혼동된다


def test_sibling_ratio_rejects_disproportionate_impulses():
    lad = ladder(*PATHS['basic'])              # 자식 로그 길이의 max/min ≈ 3.42
    assert any(w.pattern == 'impulse' for w in parse(lad, ParseParams(k=10, sibling_ratio=4.0)).interpretations(0, 0, 5))
    chart = parse(lad, ParseParams(k=10, sibling_ratio=3.0))
    assert not any(w.pattern == 'impulse' for w in chart.interpretations(0, 0, 5))
    assert chart.cuts[0].ratio_rejected >= 1


def test_max_legs_skips_long_spans():
    lad = ladder(*PATHS['w2zz'])
    chart = parse(lad, ParseParams(k=10, max_legs=3))
    assert chart.interpretations(0, 0, 7) == () and chart.interpretations(0, 1, 4) != ()
    assert chart.cuts[0].legs_skipped >= 1


def test_groups_off_requires_single_leg_children():
    lad = ladder(*PATHS['w2zz'])
    chart = parse(lad, ParseParams(k=10, allow_same_level_groups=False))
    assert chart.interpretations(0, 0, 7) == ()           # 2파가 3레그 묶음이라 불가
    assert [w.pattern for w in chart.interpretations(0, 1, 4)] == ['zigzag']   # 3레그 지그재그 자체는 가능
    basic = parse(ladder(*PATHS['basic']), ParseParams(k=10, allow_same_level_groups=False))
    assert [w.pattern for w in basic.interpretations(0, 0, 5)] == ['impulse']


from elliott.parser import enumerate_combos


def test_enumerate_combos_orders_by_index_sum_then_lexicographic():
    assert enumerate_combos((2, 3), 4) == [(0, 0), (0, 1), (1, 0), (0, 2)]
    assert len(enumerate_combos((2, 3), 99)) == 6
    assert enumerate_combos((), 5) == [()]


def test_k1_keeps_the_best_ranked_interpretation_and_counts_the_cut():
    chart = parse(ladder(*PATHS['dual']), ParseParams(k=1))
    (w,) = chart.interpretations(0, 0, 7)
    assert w.pattern == 'impulse'                          # 순위 동률, key로 'impulse' < 'zigzag'
    assert chart.cuts[0].beam_dropped >= 1


def test_injected_rank_changes_which_interpretation_survives():
    lad = ladder(*PATHS['nested'])
    simple = parse(lad, ParseParams(k=1)).interpretations(1, 0, 5)[0]
    rich = parse(lad, ParseParams(k=1, rank=lambda w: (-w.size,))).interpretations(1, 0, 5)[0]
    assert simple.children[2].pattern == 'leg' and rich.children[2].pattern == 'impulse'


def test_k2_keeps_both_wave3_readings_in_the_nested_cell():
    ws = parse(ladder(*PATHS['nested']), ParseParams(k=2)).interpretations(1, 0, 5)
    assert sorted(w.children[2].pattern for w in ws) == ['impulse', 'leg']


def test_extreme_params_do_not_raise_and_are_deterministic():
    lad = ladder(*PATHS['nested'])
    for p in (ParseParams(k=1, max_legs=1), ParseParams(k=1), ParseParams(k=1, sibling_ratio=1.0)):
        assert parse(lad, p).cells == parse(lad, p).cells


import numpy as np
from helpers import bars, chart_sig
from elliott.pivots import build_ladder

BIG = ParseParams(k=50)


def test_same_span_keeps_both_impulse_and_zigzag_readings():
    ws = parse(ladder(*PATHS['dual']), BIG).interpretations(0, 0, 7)
    assert sorted(w.pattern for w in ws) == ['impulse', 'zigzag']
    imp = next(w for w in ws if w.pattern == 'impulse')
    zz = next(w for w in ws if w.pattern == 'zigzag')
    assert [c.pattern for c in imp.children] == ['leg', 'leg', 'leg', 'zigzag', 'leg'] and imp.children[3].truncated_c
    assert [c.pattern for c in zz.children] == ['impulse', 'leg', 'leg'] and zz.children[0].truncated_fifth


@pytest.mark.parametrize('name', list(PATHS))
def test_mirror_and_600x_scale_give_identical_structure(name):
    prices, thr = PATHS[name]
    base = chart_sig(parse(ladder(prices, thr), BIG))
    assert base                                            # 비어 있으면 검증이 비는 것
    assert chart_sig(parse(ladder(mirror(prices), thr), BIG)) == base
    assert chart_sig(parse(ladder([x * 600 for x in prices], thr), BIG)) == base


@pytest.mark.parametrize('name', list(PATHS))
def test_parse_is_deterministic_and_has_no_duplicate_interpretations(name):
    lad = ladder(*PATHS[name])
    a, b = parse(lad, BIG), parse(lad, BIG)
    assert a.cells == b.cells and list(a.all_waves()) == list(b.all_waves())
    for ws in a.cells.values():
        assert len({w.key for w in ws}) == len(ws)


def _check_tree(w, tol=0.0):
    """트리 정합성과 하드 룰을 Wave 객체만으로 독립 재검사한다."""
    assert w.size == 1 + sum(c.size for c in w.children)
    if w.pattern == 'leg':
        assert w.children == ()
        return
    assert w.children[0].start == w.start and w.children[-1].end == w.end
    for a, b in zip(w.children, w.children[1:]):
        assert a.end == b.start
    s = 1 if w.start.kind == 'L' else -1
    lp = [w.start.log_price] + [c.end.log_price for c in w.children]
    if w.pattern == 'impulse':
        assert len(w.children) == 5
        assert all(c.pattern in ('leg', 'impulse') for c in w.children[0::2])
        assert all(c.pattern in ('leg', 'zigzag') for c in w.children[1::2])
        l1, l3, l5 = abs(lp[1] - lp[0]), abs(lp[3] - lp[2]), abs(lp[5] - lp[4])
        assert s * (lp[2] - lp[0]) >= -tol and l3 + tol >= min(l1, l5) and s * (lp[4] - lp[1]) >= -tol
        assert w.truncated_fifth == (s * (lp[5] - lp[3]) < 0)
    else:
        assert len(w.children) == 3
        assert all(c.pattern in ('leg', 'impulse') for c in (w.children[0], w.children[2]))
        assert w.children[1].pattern in ('leg', 'zigzag')
        assert s * (lp[2] - lp[0]) >= -tol
        assert w.truncated_c == (s * (lp[3] - lp[1]) < 0)
    for c in w.children:
        _check_tree(c, tol)


def test_random_walk_trees_are_consistent_and_obey_hard_rules():
    close = 100 * np.exp(np.cumsum(np.random.default_rng(11).normal(0, 0.01, 4000)))
    chart = parse(build_ladder(bars(close), (0.02, 0.04, 0.08)), ParseParams(k=5, max_legs=9))
    n = 0
    for w in chart.all_waves():
        _check_tree(w)
        n += w.pattern != 'leg'
    assert n > 0                                           # 0이면 길이나 seed를 늘려 검증이 비지 않게 한다


def test_no_future_leak_prefix_of_data_gives_prefix_of_chart():
    close = 100 * np.exp(np.cumsum(np.random.default_rng(5).normal(0, 0.01, 3000)))
    thr, p = (0.02, 0.05), ParseParams(k=5, max_legs=9)
    full = parse(build_ladder(bars(close), thr), p)
    part = parse(build_ladder(bars(close[:2000]), thr), p)
    assert part.cells
    for key, ws in part.cells.items():
        assert full.cells[key] == ws


def test_default_parse_params_are_the_measured_values():
    """실측(2026-12-04, 15분봉 536,307개)으로 확정한 값. 바꾸려면 설계서 12장과 사용자 확인이 필요하다."""
    assert (DEFAULT_PARSE_PARAMS.k, DEFAULT_PARSE_PARAMS.sibling_ratio, DEFAULT_PARSE_PARAMS.max_legs) == (200, 20.0, 15)
    assert DEFAULT_PARSE_PARAMS.tol == 0.0 and DEFAULT_PARSE_PARAMS.include_provisional is False


def test_default_parse_params_find_the_textbook_impulse():
    chart = parse(ladder(*PATHS['basic']), DEFAULT_PARSE_PARAMS)
    top = chart.interpretations(0, 0, 5)
    assert [w.pattern for w in top] == ['impulse']
