
import json
from typing import Any, Dict, List, Literal, Optional, Type

from pydantic import BaseModel, Field, ValidationError

from backend.app.schemas.fundamental import FundamentalAnalysisResponse
from backend.app.schemas.technical import TechnicalAnalysisResponse
from backend.app.schemas.news import NewsAnalysisResponse
from backend.app.schemas.risk import RiskAnalysisResponse


# Map each agent to its existing Pydantic response schema.
AGENT_RESPONSE_SCHEMAS: Dict[str, Type[BaseModel]] = {
    "fundamental": FundamentalAnalysisResponse,
    "technical": TechnicalAnalysisResponse,
    "news": NewsAnalysisResponse,
    "risk": RiskAnalysisResponse,
}


class AgentValidationResult(BaseModel):
    """Standard result returned after validating an agent's output."""

    agent: str
    status: Literal["valid", "invalid", "empty", "unknown_agent"]
    is_valid: bool
    data: Optional[Dict[str, Any]] = None
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    data_limitations: List[str] = Field(default_factory=list)


def model_to_dict(value: BaseModel) -> Dict[str, Any]:
    """Convert a Pydantic model to a dictionary (v1 and v2)."""
    if hasattr(value, "model_dump"):
        return value.model_dump()
    return value.dict()


def validate_agent_output(agent: str, output: Any) -> AgentValidationResult:
    """
    Validate output from Fundamental, Technical, News, or Risk Agent.

    Accepts a dictionary, JSON string, or Pydantic model.
    Rejects empty and malformed outputs.
    """

    agent_name = agent.strip().lower()

    if agent_name not in AGENT_RESPONSE_SCHEMAS:
        return AgentValidationResult(
            agent=agent_name,
            status="unknown_agent",
            is_valid=False,
            errors=[f"Unknown agent: {agent_name}"],
        )

    if output is None:
        return AgentValidationResult(
            agent=agent_name,
            status="empty",
            is_valid=False,
            errors=["Agent returned no output."],
        )

    if isinstance(output, BaseModel):
        output = model_to_dict(output)

    elif isinstance(output, str):
        if not output.strip():
            return AgentValidationResult(
                agent=agent_name,
                status="empty",
                is_valid=False,
                errors=["Agent returned an empty string."],
            )

        try:
            output = json.loads(output)
        except json.JSONDecodeError as exc:
            return AgentValidationResult(
                agent=agent_name,
                status="invalid",
                is_valid=False,
                errors=[f"Invalid JSON: {exc.msg}"],
            )

    if output is None or output == {} or output == []:
        return AgentValidationResult(
            agent=agent_name,
            status="empty",
            is_valid=False,
            errors=["Agent returned an empty response."],
        )

    if not isinstance(output, dict):
        return AgentValidationResult(
            agent=agent_name,
            status="invalid",
            is_valid=False,
            errors=["Output must be a dictionary or valid Pydantic response."],
        )

    response_schema = AGENT_RESPONSE_SCHEMAS[agent_name]

    try:
        # Support Pydantic v2 and v1.
        if hasattr(response_schema, "model_validate"):
            validated = response_schema.model_validate(output)
        else:
            validated = response_schema.parse_obj(output)

        validated_data = model_to_dict(validated)

        return AgentValidationResult(
            agent=agent_name,
            status="valid",
            is_valid=True,
            data=validated_data,
            warnings=validated_data.get("warnings") or [],
            data_limitations=validated_data.get("data_limitations") or [],
        )

    except ValidationError as exc:
        errors = [
            f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
            for error in exc.errors()
        ]

        return AgentValidationResult(
            agent=agent_name,
            status="invalid",
            is_valid=False,
            errors=errors,
        )
