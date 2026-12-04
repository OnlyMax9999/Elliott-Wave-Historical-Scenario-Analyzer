import math

import pandas as pd

from elliott.pivots import Pivot, build_ladder
from elliott.synth import synth_path

# 파서 테스트가 공유하는 합성 경로: 이름 -> (가격 목록, 임계값 튜플). 마지막 가격은 직전 극값을 확정하는 되돌림이다.
PATHS = {
    'basic': ([100, 130, 115, 175, 150, 200, 170], (0.05,)),
    'w2zz': ([100, 160, 140, 150, 125, 240, 190, 260, 215], (0.05,)),            # 2파가 지그재그
    'nested': ([100, 160, 125, 150, 140, 185, 165, 240, 190, 270, 200], (0.05, 0.2)),  # 3파가 하위 충격파
    'zigzag': ([100, 140, 118, 165, 140], (0.05,)),
    'zz_trunc': ([100, 140, 118, 135, 120], (0.05,)),                            # C파 절단
    'dual': ([100, 127.7, 119.3, 162.0, 143.4, 156.1, 144.9, 165.1, 150], (0.05,)),  # 7레그 이중 해석
}


def bars(closes, start='2020-01-01', freq='15min'):
    c = pd.Series(closes, dtype=float)
    idx = pd.date_range(start, periods=len(c), freq=freq, tz='UTC')
    return pd.DataFrame({'open': c.values, 'high': c.values, 'low': c.values,
                         'close': c.values, 'volume': 1.0}, index=idx)


def pv(i, price, kind, provisional=False):
    ts = pd.Timestamp('2020-01-01', tz='UTC') + pd.Timedelta(minutes=15 * i)
    return Pivot(i=i, ts=ts, price=price, log_price=math.log(price), kind=kind, provisional=provisional)


def seq(prices, first='L'):
    other = 'H' if first == 'L' else 'L'
    return [pv(k * 10, p, first if k % 2 == 0 else other) for k, p in enumerate(prices)]


def ladder(prices, thresholds):
    """합성 경로에서 피벗 사다리를 만든다."""
    return build_ladder(synth_path(prices), thresholds)


def sig(w):
    """파동의 구조 서명. 스케일과 미러 비교용이라 kind와 가격은 넣지 않는다."""
    return (w.pattern, w.level, w.start.i, w.end.i, w.truncated_fifth, w.truncated_c,
            tuple(sig(c) for c in w.children))


def chart_sig(chart):
    return {key: tuple(sig(w) for w in ws) for key, ws in chart.cells.items()}
