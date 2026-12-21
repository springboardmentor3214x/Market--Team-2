from typing import Any, Dict, List, Optional

from backend.app.validators.agent_output_validator import (
    AGENT_RESPONSE_SCHEMAS as AGENT_RESPONSE_MODELS,
    AgentValidationResult as ValidationResult,
    _tickers_compatible,
    validate_agent_output as validate_agent_semantic,
    validate_supervisor_handoff,
)


def validate_agent_output(
    agent_name: str,
    output: Any,
    expected_ticker: str,
    strict_semantic: bool = True,
) -> Dict[str, Any]:
    """
    Validate an agent response via the canonical semantic validator (Mohan + Prem).

    Preserves Mahveen's return/exception contract (returns validated dict or raises
    ValueError) while enforcing normalized ticker matching, NaN/range guards,
    news source URL/date checks, and semantic completeness.
    """
    result = validate_agent_semantic(
        agent=agent_name,
        output=output,
        expected_ticker=expected_ticker,
        strict_semantic=strict_semantic,
    )
    if not result.is_valid or result.data is None:
        detail = "; ".join(result.errors) or f"{agent_name} agent returned {result.status} output"
        raise ValueError(detail)
    return result.data


def extract_agent_warnings(output: Dict[str, Any]) -> List[str]:
    """Collect deduplicated warnings and data limitations from an agent response."""
    warnings = output.get("warnings") or []
    limitations = output.get("data_limitations") or []
    return list(dict.fromkeys(str(item) for item in list(warnings) + list(limitations) if item))


def is_incomplete_agent_output(
    agent_name: str,
    output: Dict[str, Any],
) -> bool:
    """
    Identify valid responses that carry insufficient underlying data.

    Delegates semantic checks to validate_agent_semantic while preserving
    Mahveen's helper signature.
    """
    if not isinstance(output, dict):
        return True
    ticker = str(output.get("ticker") or "")
    if not ticker:
        return True
    result = validate_agent_semantic(
        agent=agent_name,
        output=output,
        expected_ticker=ticker,
        strict_semantic=True,
    )
    return result.status in {"incomplete", "unavailable"}


__all__ = [
    "AGENT_RESPONSE_MODELS",
    "ValidationResult",
    "_tickers_compatible",
    "extract_agent_warnings",
    "is_incomplete_agent_output",
    "validate_agent_output",
    "validate_agent_semantic",
    "validate_supervisor_handoff",
]
