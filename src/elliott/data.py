"""Bitstamp OHLCV 수집과 정리 (ccxt, 페이지네이션 + parquet 캐시)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

EXCHANGE_ID = 'bitstamp'
SYMBOL = 'BTC/USD'
ANALYSIS_TIMEFRAME = '15m'
_OHLC = ['open', 'high', 'low', 'close']


def _cache_path(timeframe: str, symbol: str, cache_dir: Path) -> Path:
    return Path(cache_dir) / f"{EXCHANGE_ID}_{symbol.replace('/', '')}_{timeframe}.parquet"


def load_cached(
    timeframe: str = ANALYSIS_TIMEFRAME,
    symbol: str = SYMBOL,
    cache_dir: Path = Path('data_cache'),
) -> pd.DataFrame:
    """수집해 둔 캐시만 읽는다 (네트워크 없음). 캐시가 없으면 FileNotFoundError."""
    path = _cache_path(timeframe, symbol, cache_dir)
    if not path.exists():
        raise FileNotFoundError(f'캐시가 없습니다: {path} (먼저 scripts/probe_bitstamp.py로 수집)')
    return pd.read_parquet(path)


def fetch_ohlcv_all(
    timeframe: str = ANALYSIS_TIMEFRAME,
    since: str = '2011-08-01T00:00:00Z',
    symbol: str = SYMBOL,
    limit: int = 1000,
    cache_dir: Path = Path('data_cache'),
    exchange: Any = None,
) -> pd.DataFrame:
    """since부터 현재까지의 OHLCV를 수집한다. 캐시가 있으면 마지막 캔들부터 이어받는다."""
    if exchange is None:
        import ccxt  # 지연 임포트: 테스트는 가짜 거래소를 주입해 ccxt 없이 돈다

        exchange = getattr(ccxt, EXCHANGE_ID)({'enableRateLimit': True})
    if timeframe not in exchange.timeframes:
        raise ValueError(f'지원 타임프레임: {list(exchange.timeframes)}')

    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = _cache_path(timeframe, symbol, cache_dir)

    cursor = exchange.parse8601(since)
    cached = None
    if cache_file.exists():
        cached = pd.read_parquet(cache_file)
        if len(cached):
            # 마지막 캔들은 미확정일 수 있으므로 그 시각부터 다시 받는다
            cursor = int(cached.index[-1].timestamp() * 1000)
            cached = cached.iloc[:-1]

    tf_ms = exchange.parse_timeframe(timeframe) * 1000
    now_ms = exchange.milliseconds()
    rows: list[list[float]] = []
    while cursor < now_ms:
        batch = exchange.fetch_ohlcv(symbol, timeframe, since=cursor, limit=limit)
        if not batch:
            cursor += tf_ms * limit  # 초기 구간처럼 데이터 없는 페이지는 건너뛴다
            continue
        rows.extend(batch)
        nxt = batch[-1][0] + tf_ms
        if nxt <= cursor:  # 진행 없음 방지
            break
        cursor = nxt
        time.sleep(exchange.rateLimit / 1000)

    df = _to_frame(rows)
    if cached is not None and len(cached):
        df = pd.concat([cached, df])
        df = df[~df.index.duplicated(keep='last')].sort_index()
    df.to_parquet(cache_file)
    return df


def _to_frame(rows: list[list[float]]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=['ts', 'open', 'high', 'low', 'close', 'volume'])
    df['ts'] = pd.to_datetime(df['ts'], unit='ms', utc=True)
    return df.drop_duplicates('ts', keep='last').set_index('ts').sort_index()


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """가격이 0 이하인 캔들을 버리고 high/low가 open/close를 포함하도록 보정한다."""
    out = df[(df[_OHLC] > 0).all(axis=1)].copy()
    high, low = out[_OHLC].max(axis=1), out[_OHLC].min(axis=1)  # 대입 전에 원본으로 둘 다 계산
    out['high'], out['low'] = high, low
    return out


def resample(df: pd.DataFrame, rule: str = 'W-MON') -> pd.DataFrame:
    """일봉 등을 주봉/월봉으로 리샘플링한다 (예: 'W-MON', 'MS')."""
    out = df.resample(rule, label='left', closed='left').agg(
        {'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'volume': 'sum'}
    )
    return out.dropna(subset=['open'])


def add_log_prices(df: pd.DataFrame) -> pd.DataFrame:
    """엘리어트 비율 계산용 로그 가격 컬럼(log_open ... log_close)을 추가한 사본을 돌려준다."""
    return df.assign(**{f'log_{c}': np.log(df[c].astype(float)) for c in _OHLC})
