
import numpy as np
import pandas as pd


def calculate_indicators(historical_data):
    """
    Calculate technical indicators from historical OHLCV data.

    Required fields:
    date, open, high, low, close, volume
    """

    if not historical_data:
        raise ValueError("Historical stock data is empty.")

    df = pd.DataFrame(historical_data)

    required_columns = {
        "date", "open", "high", "low", "close", "volume"
    }

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {sorted(missing_columns)}"
        )

    # Convert dates and numerical columns
    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    numeric_columns = [
        "open", "high", "low", "close", "volume"
    ]

    for column in numeric_columns:
        df[column] = pd.to_numeric(
            df[column], errors="coerce"
        )

    # Remove invalid rows
    df = df.dropna(
        subset=["date"] + numeric_columns
    )

    if df.empty:
        raise ValueError("No valid historical records found.")

    # Sort dates and remove duplicates
    df = df.sort_values("date")
    df = df.drop_duplicates(
        subset=["date"], keep="last"
    )

    df = df.reset_index(drop=True)

    # Validate OHLCV values
    if (df[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("OHLC prices must be positive.")

    if (df["volume"] < 0).any():
        raise ValueError("Volume cannot be negative.")

    if (df["high"] < df["low"]).any():
        raise ValueError("High price cannot be below Low price.")

    if (
        (df["high"] < df["open"]) |
        (df["high"] < df["close"]) |
        (df["low"] > df["open"]) |
        (df["low"] > df["close"])
    ).any():
        raise ValueError("Invalid OHLC price relationship.")

    if len(df) < 2:
        raise ValueError(
            "At least 2 valid trading records are required."
        )

    close = df["close"]

    # 1. Simple Moving Averages
    df["SMA_5"] = close.rolling(
        window=5, min_periods=5
    ).mean()

    df["SMA_20"] = close.rolling(
        window=20, min_periods=20
    ).mean()

    df["SMA_50"] = close.rolling(
        window=50, min_periods=50
    ).mean()

    # 2. Exponential Moving Averages
    df["EMA_12"] = close.ewm(
        span=12, adjust=False, min_periods=12
    ).mean()

    df["EMA_26"] = close.ewm(
        span=26, adjust=False, min_periods=26
    ).mean()

    # 3. Relative Strength Index (RSI 14)
    delta = close.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / 14, adjust=False, min_periods=14
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / 14, adjust=False, min_periods=14
    ).mean()

    rs = avg_gain / avg_loss

    df["RSI_14"] = 100 - (100 / (1 + rs))

    # Handle zero-loss and zero-movement periods
    df.loc[
        (avg_loss == 0) & (avg_gain > 0), "RSI_14"
    ] = 100

    df.loc[
        (avg_loss == 0) & (avg_gain == 0), "RSI_14"
    ] = 50

    # 4. MACD (12, 26, 9)
    df["MACD"] = df["EMA_12"] - df["EMA_26"]

    df["MACD_Signal"] = df["MACD"].ewm(
        span=9, adjust=False, min_periods=9
    ).mean()

    df["MACD_Histogram"] = (
        df["MACD"] - df["MACD_Signal"]
    )

    # 5. Historical Volatility (20-day annualized)
    log_returns = np.log(
        close / close.shift(1)
    )

    df["Historical_Volatility_20"] = (
        log_returns.rolling(
            window=20, min_periods=20
        ).std(ddof=1)
        * np.sqrt(252)
        * 100
    )

    # Convert missing indicator values to None
    df = df.astype(object).where(
        pd.notna(df), None
    )

    # Convert dates to strings
    df["date"] = pd.to_datetime(
        df["date"]
    ).dt.strftime("%Y-%m-%d")

    return df.to_dict(orient="records")
