from typing import Literal

from pydantic import BaseModel, Field


class SupervisorResearchRequest(BaseModel):
    ticker_symbol: str = Field(min_length=1, max_length=20)
    market: str = Field(min_length=1, max_length=20)
    requested_period: Literal["1mo", "3mo", "6mo", "1y", "2y"] = "1y"
