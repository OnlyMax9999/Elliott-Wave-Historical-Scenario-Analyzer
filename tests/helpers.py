import math

import pandas as pd

from elliott.pivots import Pivot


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
