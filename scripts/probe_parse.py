"""계층 파싱의 처리 시간과 해석 수를 실측한다 (사용자 로컬에서 실행).

먼저 `python scripts/probe_bitstamp.py`로 캐시를 만든 뒤 이 스크립트를 돌린다. 네트워크는 쓰지 않는다.
  python scripts/probe_parse.py --k 5 --max-legs 9
  python scripts/probe_parse.py --synthetic 20000 --k 5 --max-legs 9   # 캐시 없이 동작 확인
결과는 정답 검증이 아니라 시간과 해석 규모를 보는 용도다. 실데이터로 규칙을 튜닝하지 않는다.
"""
from __future__ import annotations

import argparse
import collections
import time
from typing import Sequence

import numpy as np
import pandas as pd

from elliott.data import ANALYSIS_TIMEFRAME, clean, load_cached
from elliott.parser import ParseParams, Wave, parse
from elliott.pivots import DEFAULT_THRESHOLDS, build_ladder


def _synthetic_frame(n: int, seed: int = 0) -> pd.DataFrame:
    """로그 수익률 무작위 보행 캔들 (동작 확인용, 시드 고정)."""
    close = 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0, 0.003, n)))
    open_ = np.concatenate([[close[0]], close[:-1]])
    idx = pd.date_range('2020-01-01', periods=n, freq='15min', tz='UTC')
    return pd.DataFrame({'open': open_, 'high': np.maximum(open_, close), 'low': np.minimum(open_, close),
                         'close': close, 'volume': 1.0}, index=idx)


def _child_ratio(w: Wave) -> float:
    lengths = [abs(c.end.log_price - c.start.log_price) for c in w.children]
    return max(lengths) / min(lengths)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--k', type=int, required=True, help='칸당 상한 K')
    ap.add_argument('--ratio', type=float, default=None, help='형제 파동 로그 길이 비율 상한 (기본: 제한 없음)')
    ap.add_argument('--max-legs', type=int, default=None, help='구간당 최대 레그 수 (기본: 제한 없음)')
    ap.add_argument('--tol', type=float, default=0.0, help='허용 오차 (로그 수익률 단위)')
    ap.add_argument('--thresholds', type=str, default=None, help='쉼표로 구분한 로그 수익률 임계값 (기본: DEFAULT_THRESHOLDS)')
    ap.add_argument('--cache', type=str, default='data_cache', help='캐시 폴더')
    ap.add_argument('--synthetic', type=int, default=0, help='캐시 대신 길이 N의 무작위 보행을 쓴다')
    args = ap.parse_args(argv)

    thresholds = tuple(float(x) for x in args.thresholds.split(',')) if args.thresholds else DEFAULT_THRESHOLDS
    if args.synthetic:
        df = _synthetic_frame(args.synthetic)
        print(f'synthetic candles={len(df)}')
    else:
        df = clean(load_cached(ANALYSIS_TIMEFRAME, cache_dir=args.cache))
        print(f'timeframe={ANALYSIS_TIMEFRAME} first={df.index[0]} last={df.index[-1]} candles={len(df)}')

    t0 = time.perf_counter()
    ladder = build_ladder(df, thresholds)
    ladder_s = time.perf_counter() - t0
    print(f'ladder seconds={ladder_s:.2f} pivots per level={[len(lv) for lv in ladder]} thresholds={thresholds}')

    params = ParseParams(k=args.k, sibling_ratio=args.ratio, max_legs=args.max_legs, tol=args.tol)
    t0 = time.perf_counter()
    chart = parse(ladder, params)
    parse_s = time.perf_counter() - t0

    for lv, piv in enumerate(chart.ladder):
        cells = [ws for key, ws in chart.cells.items() if key[0] == lv]
        patterns = collections.Counter(w.pattern for ws in cells for w in ws)
        print(f'level={lv} thr={thresholds[lv]} pivots={len(piv)} cells={len(cells)} '
              f'leg={patterns["leg"]} zigzag={patterns["zigzag"]} impulse={patterns["impulse"]} '
              f'cuts={chart.cuts[lv]}')
    # 형제 비율(자식 로그 길이의 max/min) 분포: sibling_ratio 상한을 정할 때 꼬리가 어디서 시작하는지 보는 용도
    ratios = np.array([_child_ratio(w) for w in chart.all_waves() if w.children])
    if len(ratios):
        pct = ' '.join(f'p{q}={np.percentile(ratios, q):.1f}' for q in (50, 90, 99, 99.9))
        print(f'sibling ratio over {len(ratios)} non-leg waves: {pct} max={ratios.max():.1f}')
    print(f'parse seconds={parse_s:.2f} total waves={sum(1 for _ in chart.all_waves())} params={params}')


if __name__ == '__main__':
    main()
