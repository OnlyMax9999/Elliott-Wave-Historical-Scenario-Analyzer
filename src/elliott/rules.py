"""충격파 하드 룰 검증. 모든 판정은 로그 가격 기준이며 tol(로그 단위)은 위반을 완화하는 쪽으로만 작동한다."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from elliott.pivots import Pivot


@dataclass(frozen=True)
class RuleResult:
    ok: bool
    violated: tuple[str, ...]  # 'alternation', 'wave2_retrace', 'wave3_shortest', 'wave4_overlap' 중 이 순서의 부분집합
    truncated_fifth: bool


def check_impulse(p: Sequence[Pivot], tol: float = 0.0) -> RuleResult:
    """연속한 6개 피벗(p[0]~p[5])이 충격파 하드 룰을 지키는지 검사한다.

    p[0].kind == 'L'이면 상승 충격파, 'H'이면 하락 충격파다.
    """
    if len(p) != 6:
        raise ValueError('impulse needs exactly 6 pivots')
    s = 1 if p[0].kind == 'L' else -1
    kinds = ['L', 'H', 'L', 'H', 'L', 'H'] if s == 1 else ['H', 'L', 'H', 'L', 'H', 'L']
    lp = [x.log_price for x in p]
    legs_ok = all((lp[k + 1] - lp[k]) * s * (1 if k % 2 == 0 else -1) > 0 for k in range(5))
    if [x.kind for x in p] != kinds or not legs_ok:
        return RuleResult(False, ('alternation',), False)

    violated = []
    if s * (lp[2] - lp[0]) < -tol:
        violated.append('wave2_retrace')
    l1, l3, l5 = abs(lp[1] - lp[0]), abs(lp[3] - lp[2]), abs(lp[5] - lp[4])
    if l3 + tol < min(l1, l5):
        violated.append('wave3_shortest')
    if s * (lp[4] - lp[1]) < -tol:
        violated.append('wave4_overlap')
    truncated = s * (lp[5] - lp[3]) < 0
    return RuleResult(not violated, tuple(violated), truncated)


@dataclass(frozen=True)
class ZigzagResult:
    ok: bool
    violated: tuple[str, ...]  # 'alternation', 'waveB_retrace' 중 이 순서의 부분집합
    truncated_c: bool


def check_zigzag(p: Sequence[Pivot], tol: float = 0.0) -> ZigzagResult:
    """연속한 4개 피벗(A 시작, A 끝, B 끝, C 끝)이 지그재그 규칙을 지키는지 검사한다.

    p[0].kind == 'L'이면 상승 지그재그(A 상승, B 하락, C 상승), 'H'이면 하락이다.
    B파가 A파 시작점을 넘으면 위반이고, C파가 A파 끝에 못 미치는 것은 위반이 아니라 절단 표시다.
    """
    if len(p) != 4:
        raise ValueError('zigzag needs exactly 4 pivots')
    s = 1 if p[0].kind == 'L' else -1
    kinds = ['L', 'H', 'L', 'H'] if s == 1 else ['H', 'L', 'H', 'L']
    lp = [x.log_price for x in p]
    legs_ok = all((lp[k + 1] - lp[k]) * s * (1 if k % 2 == 0 else -1) > 0 for k in range(3))
    if [x.kind for x in p] != kinds or not legs_ok:
        return ZigzagResult(False, ('alternation',), False)

    violated = []
    if s * (lp[2] - lp[0]) < -tol:
        violated.append('waveB_retrace')
    truncated = s * (lp[3] - lp[1]) < 0
    return ZigzagResult(not violated, tuple(violated), truncated)


@dataclass(frozen=True)
class ImpulseHit:
    start: int  # 입력 목록 안에서 첫 피벗의 위치
    pivots: tuple[Pivot, ...]  # 6개
    result: RuleResult


def find_impulses(pivots: Sequence[Pivot], tol: float = 0.0,
                  include_provisional: bool = False) -> list[ImpulseHit]:
    """연속한 6개 피벗 창을 모두 검사해 하드 룰을 통과한 창만 입력 순서대로 돌려준다.

    provisional 피벗이 든 창은 include_provisional=True일 때만 검사한다.
    """
    hits: list[ImpulseHit] = []
    for start in range(len(pivots) - 5):
        window = tuple(pivots[start:start + 6])
        if not include_provisional and any(x.provisional for x in window):
            continue
        result = check_impulse(window, tol)
        if result.ok:
            hits.append(ImpulseHit(start, window, result))
    return hits
