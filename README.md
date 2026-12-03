# Elliott Wave Historical Scenario Analyzer

Analyze historical price data for Elliott Wave patterns and explore past scenarios.

## Setup

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Usage

```python
from elliott_wave import load_prices

prices = load_prices("prices.csv")  # CSV with date, open, high, low, close columns
```

## Development

```bash
ruff check .
pytest
```

Tests run on GitHub Actions for Python 3.11, 3.12 and 3.13 on every push to `main` and every pull request.
