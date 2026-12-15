import json
import math
from typing import Any, Dict, List, Literal, Optional, Type
from urllib.parse import urlparse

from pydantic import BaseModel, Field, ValidationError

from backend.app.schemas.fundamental import FundamentalAnalysisResponse
from backend.app.schemas.news import NewsAnalysisResponse
from backend.app.schemas.risk import RiskAnalysisResponse
from backend.app.schemas.technical import TechnicalAnalysisResponse

# Map each agent to its existing Pydantic response schema.
AGENT_RESPONSE_SCHEMAS: Dict[str, Type[BaseModel]] = {
    "fundamental": FundamentalAnalysisResponse,
    "technical": TechnicalAnalysisResponse,
    "news": NewsAnalysisResponse,
    "risk": RiskAnalysisResponse,
}

FUNDAMENTAL_NUMERIC_FIELDS = (
    "revenue",
    "net_income",
    "total_assets",
    "total_debt",
    "shareholders_equity",
    "pe_ratio",
    "pb_ratio",
    "roe",
)


class AgentValidationResult(BaseModel):
    """Standard result returned after validating an agent's output."""

    agent: str
    status: Literal["valid", "incomplete", "invalid", "empty", "unknown_agent"]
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


def _normalize_bare_ticker(ticker: str) -> str:
    clean = ticker.strip().upper()
    for suffix in (".NS", ".BO", ".BSE", ".NSE"):
        if clean.endswith(suffix):
            return clean[: -len(suffix)]
    return clean.split(".")[0]


def _extract_exchange_suffix(ticker: str) -> str:
    clean = ticker.strip().upper()
    for suffix in (".NS", ".BO", ".BSE", ".NSE"):
        if clean.endswith(suffix):
            return ".BO" if suffix in {".BO", ".BSE"} else ".NS"
    return ""


def _tickers_compatible(expected_ticker: str, returned_ticker: str) -> bool:
    """
    Checks ticker identity AND prevents cross-exchange mismatches (R07):
    - Bare symbols must match.
    - If both tickers specify an exchange suffix (.NS vs .BO), suffixes must match.
    """
    if _normalize_bare_ticker(expected_ticker) != _normalize_bare_ticker(returned_ticker):
        return False
    exp_suf = _extract_exchange_suffix(expected_ticker)
    ret_suf = _extract_exchange_suffix(returned_ticker)
    if exp_suf and ret_suf and exp_suf != ret_suf:
        return False
    return True


def _find_non_finite_numbers(value: Any, path: str = "") -> List[str]:
    """Recursively detects NaN and +/-Infinity values in validated payloads."""
    issues: List[str] = []
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        issues.append(f"{path or 'value'} contains non-finite float ({value}).")
    elif isinstance(value, dict):
        for k, v in value.items():
            sub_path = f"{path}.{k}" if path else str(k)
            issues.extend(_find_non_finite_numbers(v, sub_path))
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            issues.extend(_find_non_finite_numbers(item, f"{path}[{idx}]"))
    return issues


def _is_valid_http_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except Exception:
        return False


def _validate_numeric_ranges(agent_name: str, data: Dict[str, Any]) -> List[str]:
    errors = _find_non_finite_numbers(data)
    if agent_name == "technical":
        rsi = data.get("rsi")
        if rsi is not None and not (0.0 <= float(rsi) <= 100.0):
            errors.append(f"rsi out of range [0, 100]: {rsi}")
        vol = data.get("historical_volatility")
        if vol is not None and float(vol) < 0.0:
            errors.append(f"historical_volatility must be non-negative: {vol}")
    elif agent_name == "risk":
        vol = data.get("historical_volatility")
        if vol is not None and float(vol) < 0.0:
            errors.append(f"historical_volatility must be non-negative: {vol}")
        dd = data.get("maximum_drawdown")
        if dd is not None and not (0.0 <= float(dd) <= 1.0):
            errors.append(f"maximum_drawdown must be within [0.0, 1.0]: {dd}")
    elif agent_name == "news":
        score = data.get("sentiment_score")
        if score is not None and not (-1.0 <= float(score) <= 1.0):
            errors.append(f"sentiment_score must be within [-1.0, 1.0]: {score}")
        total = int(data.get("total_articles") or 0)
        pos = int(data.get("positive_count") or 0)
        neg = int(data.get("negative_count") or 0)
        neu = int(data.get("neutral_count") or 0)
        if pos + neg + neu > total:
            errors.append("Sentiment counts exceed total_articles.")
    return errors


def _validate_semantic_completeness(agent_name: str, data: Dict[str, Any]) -> List[str]:
    """Checks whether an output contains meaningful analysis rather than empty/insufficient placeholders."""
    incomplete_reasons: List[str] = []

    if agent_name == "fundamental":
        has_any_metric = any(data.get(field) is not None for field in FUNDAMENTAL_NUMERIC_FIELDS)
        signal = str(data.get("signal") or "").upper()
        if not has_any_metric or signal == "INSUFFICIENT_DATA":
            incomplete_reasons.append(
                "Fundamental response lacks sufficient financial metrics for meaningful analysis."
            )

    elif agent_name == "technical":
        signal = str(data.get("signal") or "").lower()
        has_indicator = any(
            data.get(field) is not None for field in ("sma", "ema", "rsi", "macd")
        )
        if signal == "insufficient_data" or not has_indicator:
            incomplete_reasons.append(
                "Technical response has insufficient historical data to compute indicators."
            )

    elif agent_name == "news":
        overall = str(data.get("overall_sentiment") or "").lower()
        total_articles = int(data.get("total_articles") or 0)
        if overall == "insufficient_data" or total_articles <= 0:
            incomplete_reasons.append(
                "News agent retrieved zero articles; coverage is unavailable."
            )
        for idx, art in enumerate(data.get("articles") or []):
            if not str(art.get("published_at") or "").strip():
                incomplete_reasons.append(f"Article[{idx}] is missing publication date.")
            art_url = art.get("url")
            if art_url and not _is_valid_http_url(str(art_url)):
                incomplete_reasons.append(f"Article[{idx}] has invalid source URL: {art_url}")

    elif agent_name == "risk":
        risk_level = str(data.get("risk_level") or "").lower()
        if risk_level == "undetermined":
            incomplete_reasons.append(
                "Risk level is undetermined due to insufficient numerical risk inputs."
            )

    return incomplete_reasons


def validate_agent_output(
    agent: str,
    output: Any,
    expected_ticker: Optional[str] = None,
    strict_semantic: bool = False,
) -> AgentValidationResult:
    """
    Validate output from Fundamental, Technical, News, or Risk Agent.

    Accepts a dictionary, JSON string, or Pydantic model.
    Distinguishes valid, incomplete (insufficient data), invalid, empty, and unknown_agent.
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
        if hasattr(response_schema, "model_validate"):
            validated = response_schema.model_validate(output)
        else:
            validated = response_schema.parse_obj(output)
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

    validated_data = model_to_dict(validated)
    preserved_warnings = list(validated_data.get("warnings") or [])
    preserved_limitations = list(validated_data.get("data_limitations") or [])

    # Check ticker consistency & exchange compatibility (A14, R07)
    if expected_ticker:
        returned_ticker = str(validated_data.get("ticker") or "").strip()
        if not _tickers_compatible(expected_ticker, returned_ticker):
            return AgentValidationResult(
                agent=agent_name,
                status="invalid",
                is_valid=False,
                data=validated_data,
                errors=[
                    f"Ticker mismatch: expected '{expected_ticker}', got '{returned_ticker}'."
                ],
                warnings=preserved_warnings,
                data_limitations=preserved_limitations,
            )

    # Check NaN / Inf and numeric ranges (A15)
    numeric_errors = _validate_numeric_ranges(agent_name, validated_data)
    if numeric_errors:
        return AgentValidationResult(
            agent=agent_name,
            status="invalid",
            is_valid=False,
            data=validated_data,
            errors=numeric_errors,
            warnings=preserved_warnings,
            data_limitations=preserved_limitations,
        )

    # Validate news article citation URLs/dates even in non-strict mode if invalid URL provided
    if agent_name == "news":
        for idx, art in enumerate(validated_data.get("articles") or []):
            art_url = art.get("url")
            if art_url and not _is_valid_http_url(str(art_url)):
                return AgentValidationResult(
                    agent=agent_name,
                    status="invalid",
                    is_valid=False,
                    data=validated_data,
                    errors=[f"Article[{idx}] has invalid URL: {art_url}"],
                    warnings=preserved_warnings,
                    data_limitations=preserved_limitations,
                )

    # Semantic completeness checks (A13, A16, A17, A18, A19)
    if strict_semantic:
        incomplete_reasons = _validate_semantic_completeness(agent_name, validated_data)
        if incomplete_reasons:
            return AgentValidationResult(
                agent=agent_name,
                status="incomplete",
                is_valid=False,
                data=validated_data,
                errors=incomplete_reasons,
                warnings=preserved_warnings,
                data_limitations=preserved_limitations,
            )

    return AgentValidationResult(
        agent=agent_name,
        status="valid",
        is_valid=True,
        data=validated_data,
        warnings=preserved_warnings,
        data_limitations=preserved_limitations,
    )


def validate_supervisor_handoff(handoff: Dict[str, Any]) -> AgentValidationResult:
    """
    Validates the consolidated Module 8 handoff payload before report generation (A21).
    """
    if not isinstance(handoff, dict) or not handoff:
        return AgentValidationResult(
            agent="supervisor_handoff",
            status="empty",
            is_valid=False,
            errors=["Supervisor handoff payload is empty."],
        )

    required_keys = (
        "ticker",
        "workflow_status",
        "agents_completed",
        "agents_failed",
        "conflicting_findings",
        "warnings",
        "data_limitations",
    )
    missing = [k for k in required_keys if k not in handoff]
    if missing:
        return AgentValidationResult(
            agent="supervisor_handoff",
            status="invalid",
            is_valid=False,
            errors=[f"Missing required handoff keys: {', '.join(missing)}"],
        )

    num_issues = _find_non_finite_numbers(handoff)
    if num_issues:
        return AgentValidationResult(
            agent="supervisor_handoff",
            status="invalid",
            is_valid=False,
            errors=num_issues,
        )

    completed = handoff.get("agents_completed") or []
    wf_status = handoff.get("workflow_status")
    if wf_status != "failed" and not completed:
        return AgentValidationResult(
            agent="supervisor_handoff",
            status="incomplete",
            is_valid=False,
            data=handoff,
            errors=["No completed agent outputs available in Module 8 handoff."],
            warnings=list(handoff.get("warnings") or []),
            data_limitations=list(handoff.get("data_limitations") or []),
        )

    return AgentValidationResult(
        agent="supervisor_handoff",
        status="valid",
        is_valid=True,
        data=handoff,
        warnings=list(handoff.get("warnings") or []),
        data_limitations=list(handoff.get("data_limitations") or []),
    )
