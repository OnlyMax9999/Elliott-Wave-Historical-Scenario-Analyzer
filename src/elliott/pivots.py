"""다중 스케일 피벗(지그재그) 추출. 모든 비교는 로그 가격 기준이다."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Literal, Sequence

import numpy as np
import pandas as pd

DEFAULT_THRESHOLDS = (0.01, 0.02, 0.04, 0.08, 0.16, 0.32)  # 로그 수익률 단위 초기값


@dataclass(frozen=True)
class Pivot:
    i: int  # 프레임 내 봉 위치(0부터)
    ts: pd.Timestamp
    price: float
    log_price: float
    kind: Literal['H', 'L']
    provisional: bool = False


def _zigzag(logs: Sequence[float], threshold: float) -> list[tuple[int, str]]:
    """로그 가격 점열에서 (점 위치, 'H'|'L') 피벗을 찾는다. 마지막 항목은 미확정 극값이다.

    방향이 정해지기 전에는 최고/최저를 추적하다가 어느 쪽 이동이 threshold 이상이 되면 첫
    피벗을 확정한다. 이후에는 극값에서 threshold 이상 되돌려질 때 그 극값을 확정한다.
    같은 값이면 먼저 나온 점이 극값을 유지한다(엄격한 부등호로만 갱신).
    threshold는 로그 수익률 단위의 양의 유한수다(0.05 = 약 5%). 아니면 ValueError.
    """
    if not (math.isfinite(threshold) and threshold > 0):
        raise ValueError(f'threshold must be a positive finite number, got {threshold!r}')
    out: list[tuple[int, str]] = []
    direction = 0  # 0 미정, +1 상승 중(고점 추적), -1 하락 중(저점 추적)
    lo = hi = ext = 0
    for j in range(1, len(logs)):
        v = logs[j]
        if direction == 0:
            if v < logs[lo]:
                lo = j
            elif v > logs[hi]:
                hi = j
            if v - logs[lo] >= threshold:
                out.append((lo, 'L'))
                direction, ext = 1, j
            elif logs[hi] - v >= threshold:
                out.append((hi, 'H'))
                direction, ext = -1, j
        elif direction == 1:
            if v > logs[ext]:
                ext = j
            elif logs[ext] - v >= threshold:
                out.append((ext, 'H'))
                direction, ext = -1, j
        else:
            if v < logs[ext]:
                ext = j
            elif v - logs[ext] >= threshold:
                out.append((ext, 'L'))
                direction, ext = 1, j
    if direction != 0:
        out.append((ext, 'H' if direction == 1 else 'L'))
    return out


def extract_pivots(df: pd.DataFrame, threshold: float) -> list[Pivot]:
    """캔들에서 로그 수익률 threshold 이상 반전하는 교대 피벗을 추출한다.

    각 봉을 두 점으로 쪼갠다: 양봉/보합(close >= open)은 저가→고가, 음봉은 고가→저가.
    """
    o, h, l, c = (df[k].to_numpy(dtype=float) for k in ('open', 'high', 'low', 'close'))
    green = c >= o
    prices = np.empty(2 * len(df))
    prices[0::2] = np.where(green, l, h)
    prices[1::2] = np.where(green, h, l)
    logs = np.log(prices).tolist()
    sel = _zigzag(logs, threshold)
    last = len(sel) - 1
    return [
        Pivot(i=pos // 2, ts=df.index[pos // 2], price=float(prices[pos]),
              log_price=logs[pos], kind=kind, provisional=(k == last))
        for k, (pos, kind) in enumerate(sel)
    ]


def derive_scale(pivots: Sequence[Pivot], threshold: float) -> list[Pivot]:
    """피벗열에 지그재그를 다시 적용해 더 큰 스케일의 부분집합을 만든다."""
    sel = _zigzag([p.log_price for p in pivots], threshold)
    last = len(sel) - 1
    return [replace(pivots[pos], provisional=(k == last)) for k, (pos, _) in enumerate(sel)]


def build_ladder(df: pd.DataFrame, thresholds: Sequence[float] = DEFAULT_THRESHOLDS) -> list[list[Pivot]]:
    """세밀한 스케일부터 큰 스케일까지의 피벗 사다리. 임계값은 엄격히 증가해야 한다."""
    thr = tuple(thresholds)
    if not thr or any(b <= a for a, b in zip(thr, thr[1:])):
        raise ValueError('thresholds must be strictly ascending')
    ladder = [extract_pivots(df, thr[0])]
    for t in thr[1:]:
        ladder.append(derive_scale(ladder[-1], t))
    return ladder
