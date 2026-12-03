import pandas as pd

class FakeExchange:
    timeframes = {'15m': '15m', '1d': '1d'}
    rateLimit = 0

    def __init__(self, candles, now_ms):
        self.candles, self.now_ms, self.calls = candles, now_ms, []

    def parse8601(self, s): return int(pd.Timestamp(s).timestamp() * 1000)
    def parse_timeframe(self, tf): return {'15m': 900, '1d': 86400}[tf]
    def milliseconds(self): return self.now_ms
    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
        self.calls.append(since)
        return [c for c in self.candles if c[0] >= since][:limit]

def make_candles(n, start='2020-01-01T00:00:00Z', step_ms=900_000, price=100.0):
    t0 = int(pd.Timestamp(start).timestamp() * 1000)
    return [[t0 + k * step_ms, price, price + 1, price - 1, price, 10.0] for k in range(n)]
