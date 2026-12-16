from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class TechnicalAnalysisRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    ticker: str = Field(..., min_length=1, max_length=20)
    period: Literal["1mo", "3mo", "6mo", "1y", "2y"] = "6mo"

    sma_period: int = Field(default=20, ge=2, le=200)
    ema_period: int = Field(default=12, ge=2, le=200)
    rsi_period: int = Field(default=14, ge=2, le=50)


class TechnicalAnalysisResponse(BaseModel):
    ticker: str

    sma: Optional[float] = None
    sma_5: Optional[float] = None
    sma_50: Optional[float] = None
    ema: Optional[float] = None
    rsi: Optional[float] = None

    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_histogram: Optional[float] = None

    historical_volatility: Optional[float] = None

    signal: Literal["bullish", "bearish", "neutral", "insufficient_data"]

    explanation: Optional[str] = None
    methodology: Optional[str] = None
    series: List[Dict[str, Any]] = Field(default_factory=list)

    warnings: List[str] = Field(default_factory=list)
    data_limitations: List[str] = Field(default_factory=list)
