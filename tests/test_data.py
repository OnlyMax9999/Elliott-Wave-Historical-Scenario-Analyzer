import pandas as pd
import pytest

from elliott_wave import load_prices


def _frame():
    return pd.DataFrame(
        {
            "Date": ["2024-01-03", "2024-01-02"],
            "Open": [2.0, 1.0],
            "High": [2.5, 1.5],
            "Low": [1.5, 0.5],
            "Close": [2.2, 1.2],
        }
    )


def test_load_prices_from_dataframe_sorts_and_indexes():
    df = load_prices(_frame())
    assert isinstance(df.index, pd.DatetimeIndex)
    assert list(df.index) == sorted(df.index)
    assert list(df.columns) == ["open", "high", "low", "close"]


def test_load_prices_from_csv(tmp_path):
    path = tmp_path / "prices.csv"
    _frame().to_csv(path, index=False)
    df = load_prices(path)
    assert len(df) == 2
    assert df["close"].iloc[0] == 1.2


def test_load_prices_missing_columns():
    with pytest.raises(ValueError, match="missing required columns"):
        load_prices(pd.DataFrame({"date": ["2024-01-01"], "close": [1.0]}))
