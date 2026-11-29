
from typing import List, Optional
from pydantic import BaseModel, Field



class TechnicalAnalysisRequest(BaseModel):
    """Input received when a user requests technical analysis."""

    symbol: str = Field(
        ...,
        min_length=1,
        max_length=20,
        description="Stock ticker symbol, e.g. IBM, AAPL or INFY"
    )

    outputsize: str = Field(
        default="compact",
        description="Historical data size: compact or full"
    )

    historical_data: Optional[List[dict]] = Field(
        default=None,
        description="Optional historical OHLCV records from Module 2"
    )

    data_source: Optional[str] = Field(
        default=None,
        description="Name of the historical data provider"
    )



class TechnicalIndicatorPoint(BaseModel):
    """One historical record with its calculated indicators."""

    date: str
    open: Optional[float] = None
    high: Optional[float] = None
    low: Optional[float] = None
    close: float
    volume: Optional[int] = None

    # Simple Moving Averages
    sma_5: Optional[float] = Field(None, alias="SMA_5")
    sma_20: Optional[float] = Field(None, alias="SMA_20")
    sma_50: Optional[float] = Field(None, alias="SMA_50")

    # Exponential Moving Averages
    ema_12: Optional[float] = Field(None, alias="EMA_12")
    ema_26: Optional[float] = Field(None, alias="EMA_26")

    # Relative Strength Index
    rsi_14: Optional[float] = Field(None, alias="RSI_14")

    # MACD
    macd: Optional[float] = Field(None, alias="MACD")
    macd_signal: Optional[float] = Field(None, alias="MACD_Signal")
    macd_histogram: Optional[float] = Field(
        None, alias="MACD_Histogram"
    )

    # Historical Volatility
    historical_volatility_20: Optional[float] = Field(
        None, alias="Historical_Volatility_20"
    )

    model_config = {
        "populate_by_name": True
    }


class TechnicalConditionSummary(BaseModel):
    """Summary of the latest historical technical conditions."""

    latest_date: str
    latest_close: Optional[float] = None
    overall_condition: str

    bullish_signals: int
    bearish_signals: int

    conditions: List[str]

    # Historical price trend
    historical_trend: str
    price_change_percentage: Optional[float] = None
    trend_description: str

    # Historical volatility
    historical_volatility: Optional[float] = None
    volatility_description: str

    macd_histogram: Optional[float] = None


class TechnicalAnalysisResponse(BaseModel):
    """Complete technical analysis agent response."""

    symbol: str
    data_source: str
    record_count: int

    summary: TechnicalConditionSummary

    historical_data: List[TechnicalIndicatorPoint]
