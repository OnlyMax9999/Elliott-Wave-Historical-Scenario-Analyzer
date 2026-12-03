"""Loading and validating historical price data."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = ("open", "high", "low", "close")


def load_prices(source: str | Path | pd.DataFrame, date_column: str = "date") -> pd.DataFrame:
    """Return an OHLC DataFrame indexed by date, sorted ascending.

    ``source`` may be a CSV path or an existing DataFrame. Column names are
    lower-cased; ``open``, ``high``, ``low`` and ``close`` are required.
    """
    df = pd.read_csv(source) if isinstance(source, (str, Path)) else source.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"missing required columns: {', '.join(missing)}")

    if date_column in df.columns:
        df[date_column] = pd.to_datetime(df[date_column])
        df = df.set_index(date_column)
    elif not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError(f"no '{date_column}' column and index is not a DatetimeIndex")

    return df.sort_index()
