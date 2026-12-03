"""테스트용 합성 파동 생성기: 목표 가격들을 로그 선형으로 잇는 OHLC."""
from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd


def synth_path(prices: Sequence[float], bars_per_leg: int = 20,
               start: str = '2020-01-01', freq: str = '15min') -> pd.DataFrame:
    """목표 가격 사이를 레그마다 bars_per_leg개 봉으로 잇는다.

    close는 레그 경계에서 목표 가격과 일치하고, open은 직전 close(첫 봉은 자기 close),
    high/low는 open과 close의 최대/최소다. 길이는 bars_per_leg * (len(prices) - 1) + 1.
    """
    logs = np.log(np.asarray(prices, dtype=float))
    closes = [np.exp(logs[0])]
    for a, b in zip(logs, logs[1:]):
        closes.extend(np.exp(np.linspace(a, b, bars_per_leg + 1))[1:])
    close = np.asarray(closes)
    open_ = np.concatenate([close[:1], close[:-1]])
    idx = pd.date_range(start, periods=len(close), freq=freq, tz='UTC')
    return pd.DataFrame({'open': open_, 'high': np.maximum(open_, close),
                         'low': np.minimum(open_, close), 'close': close, 'volume': 1.0}, index=idx)


def mirror(prices: Sequence[float]) -> list[float]:
    """첫 가격을 기준으로 로그 공간에서 대칭 이동한다 (상승 <-> 하락)."""
    p0 = prices[0]
    return [p0 * p0 / p for p in prices]
