from typing import Any

from pydantic import BaseModel, ValidationError

from backend.app.schemas.fundamental import FundamentalAnalysisResponse
from backend.app.schemas.technical import TechnicalAnalysisResponse
from backend.app.schemas.news import NewsAnalysisResponse
from backend.app.schemas.risk import RiskAnalysisResponse


AGENT_RESPONSE_MODELS = {
    "fundamental": FundamentalAnalysisResponse,
    "technical": TechnicalAnalysisResponse,
    "news": NewsAnalysisResponse,
    "risk": RiskAnalysisResponse,
}


def validate_agent_output(
    agent_name: str,
    output: Any,
    expected_ticker: str,
) -> dict[str, Any]:
    """
    Validate an agent response against its existing Pydantic schema.

    Returns the validated response as a dictionary.
    Raises ValueError when the agent name, response, or ticker is invalid.
    """

    if agent_name not in AGENT_RESPONSE_MODELS:
        raise ValueError(f"Unknown agent: {agent_name}")

    if output is None:
        raise ValueError(f"{agent_name} agent returned no output")

    response_model = AGENT_RESPONSE_MODELS[agent_name]

    try:
        if isinstance(output, BaseModel):
            validated_output = response_model.model_validate(
                output.model_dump()
            )
        else:
            validated_output = response_model.model_validate(output)

    except ValidationError as error:
        raise ValueError(
            f"{agent_name} agent returned an invalid response: {error}"
        ) from error

    result = validated_output.model_dump()

    returned_ticker = str(result.get("ticker", "")).strip().upper()
    requested_ticker = expected_ticker.strip().upper()

    if not returned_ticker:
        raise ValueError(
            f"{agent_name} agent response does not contain a ticker"
        )

    if returned_ticker != requested_ticker:
        raise ValueError(
            f"{agent_name} agent returned ticker {returned_ticker}; "
            f"expected {requested_ticker}"
        )

    return result


def extract_agent_warnings(output: dict[str, Any]) -> list[str]:
    """Collect warnings and data limitations from an agent response."""

    warnings = output.get("warnings") or []
    limitations = output.get("data_limitations") or []

    return list(dict.fromkeys(
        str(item)
        for item in warnings + limitations
        if item
    ))


def is_incomplete_agent_output(
    agent_name: str,
    output: dict[str, Any],
) -> bool:
    """
    Identify valid but incomplete agent responses.

    Insufficient data is not treated as an execution failure.
    """

    if agent_name == "technical":
        return output.get("signal") == "insufficient_data"

    if agent_name == "news":
        return output.get("overall_sentiment") == "insufficient_data"

    if agent_name == "risk":
        return output.get("risk_level") == "undetermined"

    if agent_name == "fundamental":
        important_fields = (
            "revenue",
            "net_income",
            "total_assets",
            "total_debt",
            "shareholders_equity",
        )

        return all(output.get(field) is None for field in important_fields)

    return False
