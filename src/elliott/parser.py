"""계층 파싱 엔진: 피벗 사다리에서 구간별 파동 해석 트리를 만드는 구간 차트 DP.

레벨마다 구간 (u, v)를 레그 수가 짧은 것부터 채운다. 모든 길이와 비율은 로그 가격 기준이다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Iterator, Sequence

from elliott.pivots import Pivot
from elliott.rules import check_impulse, check_zigzag

RankFn = Callable[['Wave'], tuple]  # 작을수록 먼저 남는다


@dataclass(frozen=True)
class Wave:
    """해석 트리의 한 노드. pattern은 'leg', 'impulse', 'zigzag' 중 하나다."""
    level: int
    pattern: str
    start: Pivot
    end: Pivot
    children: tuple['Wave', ...] = ()
    truncated_fifth: bool = False
    truncated_c: bool = False
    size: int = field(init=False, compare=False, repr=False)  # 자신 포함 노드 수
    key: tuple = field(init=False, compare=False, repr=False)  # 구조 키 (레벨 제외)

    def __post_init__(self) -> None:
        object.__setattr__(self, 'size', 1 + sum(c.size for c in self.children))
        object.__setattr__(self, 'key', (self.pattern, (self.start.i, self.start.kind),
                                         (self.end.i, self.end.kind), tuple(c.key for c in self.children)))


def default_rank(w: Wave) -> tuple:
    """임시 순위: 절단되지 않은 것, 노드 수가 적은 것 먼저. 점수화(M4)가 대체한다."""
    return (int(w.truncated_fifth or w.truncated_c), w.size)


@dataclass(frozen=True)
class ParseParams:
    k: int
    sibling_ratio: float | None = None
    max_legs: int | None = None
    tol: float = 0.0
    allow_same_level_groups: bool = True
    include_provisional: bool = False
    rank: RankFn = default_rank

    def __post_init__(self) -> None:
        if self.k < 1:
            raise ValueError('k must be >= 1')
        if self.sibling_ratio is not None and not (math.isfinite(self.sibling_ratio) and self.sibling_ratio >= 1):
            raise ValueError('sibling_ratio must be a finite number >= 1 or None')
        if self.max_legs is not None and self.max_legs < 1:
            raise ValueError('max_legs must be >= 1 or None')
        if not (math.isfinite(self.tol) and self.tol >= 0):
            raise ValueError('tol must be a finite number >= 0')


@dataclass(frozen=True)
class CutStats:
    ratio_rejected: int = 0  # 비율 제한으로 버려진 경계 조합 수
    legs_skipped: int = 0    # max_legs 초과로 건너뛴 구간 (u, v)의 수
    beam_dropped: int = 0    # K 초과로 버려진 해석 수


@dataclass(frozen=True)
class Chart:
    ladder: tuple[tuple[Pivot, ...], ...]                 # 파싱에 실제로 쓴 피벗 (provisional 제외 후)
    params: ParseParams
    cells: dict[tuple[int, int, int], tuple[Wave, ...]]   # (level, u, v) -> 해석. 비면 키가 없다
    cuts: dict[int, CutStats]                             # 레벨별 가지치기 기록

    def interpretations(self, level: int, u: int, v: int) -> tuple[Wave, ...]:
        return self.cells.get((level, u, v), ())

    def all_waves(self) -> Iterator[Wave]:
        """셀 키 오름차순, 셀 안 순서대로 돌려준다. 자식은 따라가지 않는다."""
        for key in sorted(self.cells):
            yield from self.cells[key]


# 분할 패턴별 파동 위치마다 허용되는 자식 패턴 (결정 3)
_ALLOWED = {
    'impulse': (('leg', 'impulse'), ('leg', 'zigzag'), ('leg', 'impulse'), ('leg', 'zigzag'), ('leg', 'impulse')),
    'zigzag': (('leg', 'impulse'), ('leg', 'zigzag'), ('leg', 'impulse')),
}
_PARTS = {'impulse': 5, 'zigzag': 3}


def _odd_compositions(total: int, parts: int) -> Iterator[tuple[int, ...]]:
    """total을 홀수 parts개의 합으로 나누는 방법을 사전순으로 돌려준다 (파동은 항상 홀수 레그)."""
    if parts == 1:
        if total % 2 == 1:
            yield (total,)
        return
    for first in range(1, total - (parts - 1) + 1, 2):
        for rest in _odd_compositions(total - first, parts - 1):
            yield (first,) + rest


def _splits(piv: Sequence[Pivot], cells: dict, lv: int, u: int, v: int, pattern: str,
            params: ParseParams) -> list[Wave]:
    """같은 레벨 피벗으로 구간 (u, v)를 pattern으로 나눈 해석 후보를 모두 만든다."""
    parts = _PARTS[pattern]
    out: list[Wave] = []
    for comp in _odd_compositions(v - u, parts):
        if not params.allow_same_level_groups and any(c != 1 for c in comp):
            continue
        idx = [u]
        for c in comp:
            idx.append(idx[-1] + c)
        bounds = [piv[x] for x in idx]
        result = check_impulse(bounds, params.tol) if pattern == 'impulse' else check_zigzag(bounds, params.tol)
        if not result.ok:
            continue
        lists = []
        for j in range(parts):
            allowed = [w for w in cells.get((lv, idx[j], idx[j + 1]), ()) if w.pattern in _ALLOWED[pattern][j]]
            if not allowed:
                break
            lists.append(allowed)
        else:
            children = tuple(lst[0] for lst in lists)  # 임시: Task 7에서 조합 열거로 교체
            out.append(Wave(lv, pattern, piv[u], piv[v], children,
                            truncated_fifth=getattr(result, 'truncated_fifth', False),
                            truncated_c=getattr(result, 'truncated_c', False)))
    return out


def parse(ladder: Sequence[Sequence[Pivot]], params: ParseParams) -> Chart:
    """피벗 사다리(레벨 0이 가장 세밀)에서 구간 차트를 만든다."""
    levels = tuple(
        tuple(p for p in level if params.include_provisional or not p.provisional) for level in ladder)
    cells: dict[tuple[int, int, int], tuple[Wave, ...]] = {}
    cuts: dict[int, CutStats] = {}
    for lv, piv in enumerate(levels):
        n = len(piv)
        for m in range(1, n, 2):  # 구간의 레그 수는 홀수
            for u in range(n - m):
                v = u + m
                if m == 1:
                    cands = [Wave(lv, 'leg', piv[u], piv[v])]
                else:
                    cands = [w for pattern in ('impulse', 'zigzag')
                             for w in _splits(piv, cells, lv, u, v, pattern, params)]
                if cands:
                    cells[(lv, u, v)] = tuple(cands)
        cuts[lv] = CutStats()
    return Chart(levels, params, cells, cuts)
