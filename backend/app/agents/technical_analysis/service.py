
from backend.app.agents.technical_analysis.data_fetcher import (
    fetch_daily_prices
)

from backend.app.agents.technical_analysis.indicators import (
    calculate_indicators
)

from backend.app.agents.technical_analysis.conditions import (
    evaluate_conditions
)

from backend.app.agents.technical_analysis.schemas import (
    TechnicalAnalysisResponse
)


def run_technical_analysis(
    symbol: str,
    outputsize: str = "compact",
    historical_data: list = None,
    data_source: str = None
):
    """
    Run the complete Technical Analysis Agent.

    Workflow:
    1. Use Module 2 historical data when supplied.
    2. Otherwise, fetch data from Alpha Vantage.
    3. Calculate technical indicators.
    4. Evaluate historical market conditions.
    5. Return structured output for Supervisor integration.
    """

    symbol = symbol.strip().upper()

    if not symbol:
        raise ValueError("Stock symbol cannot be empty.")

    # Step 1: Get historical stock data
    if historical_data is not None:

        if not historical_data:
            raise ValueError("Historical stock data is empty.")

        stock_data = {
            "symbol": symbol,
            "data_source": data_source or "Module 2 Historical Data",
            "record_count": len(historical_data),
            "historical_data": historical_data
        }

    else:
        stock_data = fetch_daily_prices(
            symbol=symbol,
            outputsize=outputsize
        )

    # Step 2: Calculate technical indicators
    indicator_data = calculate_indicators(
        stock_data["historical_data"]
    )

    # Step 3: Evaluate historical technical conditions
    summary = evaluate_conditions(indicator_data)

    # Step 4: Prepare structured response
    result = {
        "symbol": stock_data["symbol"],
        "data_source": stock_data["data_source"],
        "record_count": len(indicator_data),
        "summary": summary,
        "historical_data": indicator_data
    }

    # Step 5: Validate response using Pydantic
    return TechnicalAnalysisResponse.model_validate(result)
