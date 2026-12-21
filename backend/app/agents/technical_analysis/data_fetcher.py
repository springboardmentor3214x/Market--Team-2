import logging
import os
import requests
from dotenv import load_dotenv

# Load API key from the project root .env file
PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "..")
)
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

API_KEY = os.getenv("ALPHA_VANTAGE_API_KEY") or settings.ALPHA_VANTAGE_API_KEY

BASE_URL = "https://www.alphavantage.co/query"


def _fetch_from_yfinance(symbol: str, outputsize: str = "compact"):
    """Fallback OHLCV fetcher using yfinance when Alpha Vantage key is missing or unavailable."""
    try:
        import yfinance as yf
    except ImportError as exc:
        raise ValueError(
            "Alpha Vantage API key is missing and yfinance is not installed."
        ) from exc

    period = "6mo" if outputsize == "compact" else "2y"
    # Map bare common NSE tickers if needed without altering explicit US/exchange symbols
    from backend.app.services.supervisor_market_context import resolve_ticker_and_market

    _, yf_symbol, _ = resolve_ticker_and_market(symbol)
    ticker_obj = yf.Ticker(yf_symbol)
    hist = ticker_obj.history(period=period, timeout=15)

    if (hist is None or hist.empty) and yf_symbol != symbol:
        ticker_obj = yf.Ticker(symbol)
        hist = ticker_obj.history(period=period, timeout=15)

    if hist is None or hist.empty:
        raise ValueError(f"No historical stock data found for '{symbol}'.")

    records = []
    for idx, row in hist.iterrows():
        open_p = float(row["Open"])
        high_p = float(row["High"])
        low_p = float(row["Low"])
        close_p = float(row["Close"])
        volume = int(row["Volume"]) if row.get("Volume") is not None else 0
        if min(open_p, high_p, low_p, close_p) <= 0 or volume < 0:
            continue
        # Ensure strict OHLC relationship consistency
        high_p = max(high_p, open_p, close_p)
        low_p = min(low_p, open_p, close_p)
        records.append({
            "date": idx.strftime("%Y-%m-%d"),
            "open": open_p,
            "high": high_p,
            "low": low_p,
            "close": close_p,
            "volume": volume,
        })

    records.sort(key=lambda item: item["date"])
    if outputsize == "compact" and len(records) > 100:
        records = records[-100:]

    if not records:
        raise ValueError(f"No valid historical OHLCV records returned for '{symbol}'.")

    return {
        "symbol": symbol,
        "data_source": "Yahoo Finance (yfinance)",
        "record_count": len(records),
        "historical_data": records,
    }


def fetch_daily_prices(symbol: str, outputsize: str = "compact"):
    """
    Fetch daily historical stock prices from Alpha Vantage when an API key is
    configured (for non-Indian symbols), falling back automatically to Yahoo
    Finance (yfinance) when the key is missing, rate-limited, or unavailable.

    Args:
        symbol: Stock ticker symbol, e.g. IBM, AAPL, INFY, or INFY.NS.
        outputsize: 'compact' (latest 100 records) or 'full'.

    Returns:
        Historical OHLCV records sorted from oldest to newest.
    """
    symbol = symbol.strip().upper()

    if not symbol:
        raise ValueError("Stock symbol cannot be empty.")

    if outputsize not in ("compact", "full"):
        raise ValueError("outputsize must be compact or full.")

    api_key = os.getenv("ALPHA_VANTAGE_API_KEY") or settings.ALPHA_VANTAGE_API_KEY or API_KEY
    is_indian_symbol = symbol.endswith((".NS", ".BO", ".BSE", ".NSE"))

    if api_key and not is_indian_symbol:
        params = {
            "function": "TIME_SERIES_DAILY",
            "symbol": symbol,
            "outputsize": outputsize,
            "apikey": api_key,
        }
        try:
            response = requests.get(BASE_URL, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()
            time_series = data.get("Time Series (Daily)")
            if time_series:
                records = []
                for date, values in time_series.items():
                    records.append({
                        "date": date,
                        "open": float(values["1. open"]),
                        "high": float(values["2. high"]),
                        "low": float(values["3. low"]),
                        "close": float(values["4. close"]),
                        "volume": int(values["5. volume"]),
                    })
                records.sort(key=lambda item: item["date"])
                return {
                    "symbol": symbol,
                    "data_source": "Alpha Vantage",
                    "record_count": len(records),
                    "historical_data": records,
                }
            message = (
                data.get("Error Message")
                or data.get("Note")
                or data.get("Information")
                or "No historical stock data returned."
            )
            logger.warning("Alpha Vantage returned no series for %s (%s); trying yfinance.", symbol, message)
        except requests.RequestException as error:
            logger.warning("Alpha Vantage request failed for %s (%s); trying yfinance.", symbol, error)
    elif not api_key:
        logger.info("ALPHA_VANTAGE_API_KEY not configured; using yfinance fallback for %s.", symbol)

    return _fetch_from_yfinance(symbol=symbol, outputsize=outputsize)
