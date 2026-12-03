"""Bitstamp 15분봉 수집과 피벗 추출을 실측한다 (사용자 로컬에서 실행: python scripts/probe_bitstamp.py)."""
import time

from elliott.data import ANALYSIS_TIMEFRAME, clean, fetch_ohlcv_all
from elliott.pivots import DEFAULT_THRESHOLDS, derive_scale, extract_pivots


def main() -> None:
    t0 = time.perf_counter()
    raw = fetch_ohlcv_all()
    fetch_s = time.perf_counter() - t0
    print(f'timeframe={ANALYSIS_TIMEFRAME} first={raw.index[0]} last={raw.index[-1]} '
          f'candles={len(raw)} fetch_seconds={fetch_s:.1f}')

    df = clean(raw)
    print(f'after clean: candles={len(df)}')

    level = None
    for thr in DEFAULT_THRESHOLDS:
        t0 = time.perf_counter()
        level = extract_pivots(df, thr) if level is None else derive_scale(level, thr)
        print(f'threshold={thr:.2f} pivots={len(level)} seconds={time.perf_counter() - t0:.2f}')


if __name__ == '__main__':
    main()
