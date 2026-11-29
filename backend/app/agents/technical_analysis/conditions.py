
def evaluate_conditions(indicator_data):
    """
    Evaluate technical indicators and identify historical
    market conditions. This is not a stock price prediction.
    """

    if not indicator_data:
        raise ValueError("Indicator data is empty.")

    latest = indicator_data[-1]
    first = indicator_data[0]

    def get_value(record, key):
        value = record.get(key)
        return float(value) if value is not None else None

    close = get_value(latest, "close")
    first_close = get_value(first, "close")

    sma_5 = get_value(latest, "SMA_5")
    sma_20 = get_value(latest, "SMA_20")
    sma_50 = get_value(latest, "SMA_50")

    rsi = get_value(latest, "RSI_14")
    macd = get_value(latest, "MACD")
    signal = get_value(latest, "MACD_Signal")
    histogram = get_value(latest, "MACD_Histogram")

    conditions = []
    bullish_signals = 0
    bearish_signals = 0

    # 1. Price compared with SMA 5
    if close is not None and sma_5 is not None:
        if close > sma_5:
            conditions.append("Price is above SMA 5 (Bullish)")
            bullish_signals += 1
        elif close < sma_5:
            conditions.append("Price is below SMA 5 (Bearish)")
            bearish_signals += 1
        else:
            conditions.append("Price is equal to SMA 5 (Neutral)")

    # 2. Price compared with SMA 20
    if close is not None and sma_20 is not None:
        if close > sma_20:
            conditions.append("Price is above SMA 20 (Bullish)")
            bullish_signals += 1
        elif close < sma_20:
            conditions.append("Price is below SMA 20 (Bearish)")
            bearish_signals += 1
        else:
            conditions.append("Price is equal to SMA 20 (Neutral)")

    # 3. Price compared with SMA 50
    if close is not None and sma_50 is not None:
        if close > sma_50:
            conditions.append("Price is above SMA 50 (Bullish)")
            bullish_signals += 1
        elif close < sma_50:
            conditions.append("Price is below SMA 50 (Bearish)")
            bearish_signals += 1
        else:
            conditions.append("Price is equal to SMA 50 (Neutral)")

    # 4. RSI condition
    if rsi is not None:
        if rsi > 70:
            conditions.append("RSI indicates overbought conditions")
            bearish_signals += 1
        elif rsi < 30:
            conditions.append("RSI indicates oversold conditions")
            bullish_signals += 1
        else:
            conditions.append("RSI is in the neutral range")

    # 5. MACD condition
    if macd is not None and signal is not None:
        if macd > signal:
            conditions.append("MACD is above its signal line (Bullish)")
            bullish_signals += 1
        elif macd < signal:
            conditions.append("MACD is below its signal line (Bearish)")
            bearish_signals += 1
        else:
            conditions.append("MACD equals its signal line (Neutral)")

    # 6. Overall technical condition
    if bullish_signals > bearish_signals:
        overall_condition = "Bullish"
    elif bearish_signals > bullish_signals:
        overall_condition = "Bearish"
    else:
        overall_condition = "Mixed"

    # 7. Historical price trend
    if (
        first_close is not None
        and close is not None
        and first_close > 0
    ):
        price_change_pct = (
            (close - first_close) / first_close
        ) * 100

        if price_change_pct > 0.5:
            historical_trend = "Upward"
        elif price_change_pct < -0.5:
            historical_trend = "Downward"
        else:
            historical_trend = "Mixed"

        trend_description = (
            f"Price changed by {price_change_pct:.2f}% "
            f"over the available historical period."
        )
    else:
        price_change_pct = None
        historical_trend = "Insufficient Data"
        trend_description = (
            "Insufficient data to identify the historical price trend."
        )

    # 8. Historical volatility
    volatility = get_value(
        latest, "Historical_Volatility_20"
    )

    if volatility is not None:
        volatility_description = (
            f"Annualized 20-day historical volatility is "
            f"{volatility:.2f}%"
        )
    else:
        volatility_description = (
            "Insufficient data to calculate historical volatility"
        )

    return {
        "latest_date": latest.get("date"),
        "latest_close": close,
        "overall_condition": overall_condition,
        "bullish_signals": bullish_signals,
        "bearish_signals": bearish_signals,
        "conditions": conditions,
        "historical_trend": historical_trend,
        "price_change_percentage": price_change_pct,
        "trend_description": trend_description,
        "historical_volatility": volatility,
        "volatility_description": volatility_description,
        "macd_histogram": histogram
    }
