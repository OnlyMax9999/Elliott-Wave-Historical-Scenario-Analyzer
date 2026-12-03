import numpy as np, pandas as pd, pytest
from conftest import FakeExchange, make_candles
from elliott.data import clean, resample, add_log_prices, fetch_ohlcv_all, load_cached

def test_clean_drops_nonpositive_and_repairs_high_low():
    idx = pd.date_range('2020-01-01', periods=3, freq='15min', tz='UTC')
    df = pd.DataFrame({'open': [100, 0, 100], 'high': [99, 5, 110], 'low': [101, 1, 90],
                       'close': [100, 2, 105], 'volume': [1, 1, 1]}, index=idx)
    out = clean(df)
    assert len(out) == 2
    assert out.iloc[0]['high'] == 101 and out.iloc[0]['low'] == 99

def test_resample_weekly_ohlcv():
    idx = pd.date_range('2020-01-06', periods=14, freq='D', tz='UTC')  # 월요일 시작
    o = np.arange(1, 15, dtype=float)
    df = pd.DataFrame({'open': o, 'high': o + 10, 'low': o - 10, 'close': o, 'volume': 1.0}, index=idx)
    w = resample(df, 'W-MON')
    assert w.iloc[0].tolist() == [1, 17, -9, 7, 7]
    assert w.iloc[1].tolist() == [8, 24, -2, 14, 7]

def test_add_log_prices_matches_numpy_log():
    df = pd.DataFrame({'open': [100.0], 'high': [110.0], 'low': [90.0], 'close': [105.0]})
    assert add_log_prices(df)['log_high'].iloc[0] == pytest.approx(np.log(110.0))

def test_fetch_paginates_and_skips_empty_pages(tmp_path):
    candles = make_candles(25, start='2020-01-02T00:00:00Z')
    ex = FakeExchange(candles, now_ms=candles[-1][0] + 900_000)
    df = fetch_ohlcv_all('15m', since='2020-01-01T00:00:00Z', limit=10, cache_dir=tmp_path, exchange=ex)
    assert len(df) == 25 and df.index.is_monotonic_increasing and df.index.tz is not None

def test_fetch_resumes_from_cache_and_replaces_last_candle(tmp_path):
    candles = make_candles(25)
    ex = FakeExchange(candles, now_ms=candles[-1][0] + 900_000)
    fetch_ohlcv_all('15m', since='2020-01-01T00:00:00Z', limit=10, cache_dir=tmp_path, exchange=ex)
    new = candles[:24] + [candles[24][:4] + [999.0, 10.0]] + make_candles(5, start='2020-01-01T06:15:00Z')
    ex2 = FakeExchange(new, now_ms=new[-1][0] + 900_000)
    out = fetch_ohlcv_all('15m', since='2020-01-01T00:00:00Z', limit=10, cache_dir=tmp_path, exchange=ex2)
    assert len(out) == 30 and out.index.is_unique
    assert out['close'].iloc[24] == 999.0
    assert min(ex2.calls) == candles[24][0]


def test_load_cached_returns_the_cached_frame(tmp_path):
    candles = make_candles(25)
    ex = FakeExchange(candles, now_ms=candles[-1][0] + 900_000)
    df = fetch_ohlcv_all('15m', since='2020-01-01T00:00:00Z', limit=10, cache_dir=tmp_path, exchange=ex)
    pd.testing.assert_frame_equal(load_cached('15m', cache_dir=tmp_path), df)

def test_load_cached_raises_when_cache_is_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_cached('15m', cache_dir=tmp_path)
