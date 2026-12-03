# Elliott Wave Historical Scenario Analyzer

Tools for finding swing structure in historical OHLC data and building
Elliott Wave scenarios on top of it.

## Swing pivot detection

`ewave.detect_pivots` runs a zigzag over bar highs and lows and returns
alternating swing highs and lows. A pivot is confirmed once price reverses
from it by at least the threshold.

```python
from ewave import detect_pivots, detect_pivots_ohlc

pivots = detect_pivots(highs, lows, threshold=0.05)            # 5% swings
pivots = detect_pivots(highs, lows, threshold=2.0, mode="absolute")
pivots = detect_pivots_ohlc(df, threshold=0.05)                # DataFrame with High/Low columns

for p in pivots:
    print(p.index, p.label, p.kind.value, p.price, p.confirmed_at)
```

- **Wicks count.** Highs come from `high`, lows from `low`.
- **Symmetric percent threshold.** The move is measured against the lower of
  the two prices, so 100 → 105 and 105 → 100 are both 5%. A confirmed low can
  never be undercut without first confirming a new high (and vice versa).
- **No look-ahead.** Each pivot records `confirmed_at`, the bar on which the
  reversal was first known. Running on a prefix of the data gives exactly the
  pivots with `confirmed_at` inside that prefix, so historical replays are
  honest.
- **Trailing pivot.** The last, still-forming extreme is included with
  `confirmed_at=None`; pass `include_last=False` to drop it.
- **Outside bars.** Intrabar order is unknown, so a bar that both extends the
  current swing and reverses from it counts as an extension only.

## Development

```bash
pip install -e ".[dev,pandas]"
pytest
```
