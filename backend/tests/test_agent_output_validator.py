
import pytest

from backend.app.validators.agent_output_validator import (
    validate_agent_output,
)


# ---------------------------------
# General validation tests
# ---------------------------------

def test_empty_output_is_rejected():
    result = validate_agent_output("technical", None)

    assert result.is_valid is False
    assert result.status == "empty"


def test_empty_dictionary_is_rejected():
    result = validate_agent_output("news", {})

    assert result.is_valid is False
    assert result.status == "empty"


def test_unknown_agent_is_rejected():
    result = validate_agent_output("unknown", {"ticker": "INFY"})

    assert result.is_valid is False
    assert result.status == "unknown_agent"


def test_invalid_json_is_rejected():
    result = validate_agent_output("technical", "{invalid json}")

    assert result.is_valid is False
    assert result.status == "invalid"


# ---------------------------------
# Technical Agent tests
# ---------------------------------

def test_invalid_technical_signal_is_rejected():
    output = {
        "ticker": "INFY",
        "signal": "wrong_value",
    }

    result = validate_agent_output("technical", output)

    assert result.is_valid is False
    assert result.status == "invalid"
    assert any("signal" in error for error in result.errors)


def test_valid_technical_response_is_accepted():
    output = {
        "ticker": "INFY",
        "signal": "insufficient_data",
    }

    result = validate_agent_output("technical", output)

    assert result.is_valid is True
    assert result.status == "valid"
    assert result.data["ticker"] == "INFY"


def test_valid_json_response_is_accepted():
    output = '{"ticker": "INFY", "signal": "insufficient_data"}'

    result = validate_agent_output("technical", output)

    assert result.is_valid is True
    assert result.status == "valid"


# ---------------------------------
# Fundamental Agent tests
# ---------------------------------

def test_valid_fundamental_response_is_accepted():
    output = {
        "ticker": "INFY",
        "company_name": "Infosys",
        "revenue": 1000.0,
        "net_income": 150.0,
    }

    result = validate_agent_output("fundamental", output)

    assert result.is_valid is True
    assert result.status == "valid"
    assert result.data["ticker"] == "INFY"


def test_invalid_fundamental_revenue_is_rejected():
    output = {
        "ticker": "INFY",
        "revenue": "not-a-number",
    }

    result = validate_agent_output("fundamental", output)

    assert result.is_valid is False
    assert result.status == "invalid"


# ---------------------------------
# News Agent tests
# ---------------------------------

def test_valid_news_response_is_accepted():
    output = {
        "ticker": "INFY",
        "overall_sentiment": "positive",
        "total_articles": 2,
        "positive_count": 2,
        "negative_count": 0,
        "neutral_count": 0,
    }

    result = validate_agent_output("news", output)

    assert result.is_valid is True
    assert result.status == "valid"
    assert result.data["overall_sentiment"] == "positive"


def test_invalid_news_sentiment_is_rejected():
    output = {
        "ticker": "INFY",
        "overall_sentiment": "very_positive",
        "total_articles": 2,
        "positive_count": 2,
        "negative_count": 0,
        "neutral_count": 0,
    }

    result = validate_agent_output("news", output)

    assert result.is_valid is False
    assert result.status == "invalid"


# ---------------------------------
# Risk Agent tests
# ---------------------------------

def test_valid_risk_response_is_accepted():
    output = {
        "ticker": "INFY",
        "risk_level": "moderate",
        "historical_volatility": 0.25,
        "maximum_drawdown": 0.15,
    }

    result = validate_agent_output("risk", output)

    assert result.is_valid is True
    assert result.status == "valid"
    assert result.data["risk_level"] == "moderate"


def test_invalid_risk_level_is_rejected():
    output = {
        "ticker": "INFY",
        "risk_level": "extreme",
    }

    result = validate_agent_output("risk", output)

    assert result.is_valid is False
    assert result.status == "invalid"


# ---------------------------------
# Agent registration test
# ---------------------------------

@pytest.mark.parametrize(
    "agent",
    ["fundamental", "technical", "news", "risk"],
)
def test_all_four_agents_are_registered(agent):
    from backend.app.validators.agent_output_validator import (
        AGENT_RESPONSE_SCHEMAS,
    )

    assert agent in AGENT_RESPONSE_SCHEMAS
