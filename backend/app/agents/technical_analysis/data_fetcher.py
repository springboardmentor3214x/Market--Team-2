
import os
import requests
from dotenv import load_dotenv

# Load API key from the project root .env file
PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "..")
)
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

from backend.app.core.config import settings

API_KEY = os.getenv("ALPHA_VANTAGE_API_KEY") or settings.ALPHA_VANTAGE_API_KEY

BASE_URL = "https://www.alphavantage.co/query"


def fetch_daily_prices(symbol: str, outputsize: str = "compact"):
    """
    Fetch daily historical stock prices from Alpha Vantage.

    Args:
        symbol: Stock ticker symbol, e.g. IBM or AAPL.
        outputsize: 'compact' (latest 100 records) or 'full'.

    Returns:
        Historical OHLCV records sorted from oldest to newest.
    """

    if not API_KEY:
        raise ValueError("Alpha Vantage API key is missing.")

    symbol = symbol.strip().upper()

    if not symbol:
        raise ValueError("Stock symbol cannot be empty.")

    if outputsize not in ("compact", "full"):
        raise ValueError("outputsize must be compact or full.")

    params = {
        "function": "TIME_SERIES_DAILY",
        "symbol": symbol,
        "outputsize": outputsize,
        "apikey": API_KEY
    }

    try:
        response = requests.get(BASE_URL, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()

    except requests.RequestException as error:
        raise RuntimeError(f"Stock data request failed: {error}")

    time_series = data.get("Time Series (Daily)")

    if not time_series:
        message = (
            data.get("Error Message")
            or data.get("Note")
            or data.get("Information")
            or "No historical stock data returned."
        )
        raise ValueError(message)

    records = []

    for date, values in time_series.items():
        records.append({
            "date": date,
            "open": float(values["1. open"]),
            "high": float(values["2. high"]),
            "low": float(values["3. low"]),
            "close": float(values["4. close"]),
            "volume": int(values["5. volume"])
        })

    # Sort chronologically: oldest date first
    records.sort(key=lambda item: item["date"])

    return {
        "symbol": symbol,
        "data_source": "Alpha Vantage",
        "record_count": len(records),
        "historical_data": records
    }
