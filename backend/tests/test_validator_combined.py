import unittest

from backend.app.validators.agent_output_validator import (
    AGENT_RESPONSE_SCHEMAS,
    validate_agent_output,
    validate_supervisor_handoff,
)


class TestCombinedAgentOutputValidator(unittest.TestCase):
    # ── Mohan's baseline schema tests ─────────────────────────────────────────
    def test_empty_output_is_rejected(self):
        result = validate_agent_output("technical", None)
        self.assertFalse(result.is_valid)
        self.assertEqual(result.status, "empty")

    def test_empty_dictionary_is_rejected(self):
        result = validate_agent_output("news", {})
        self.assertFalse(result.is_valid)
        self.assertEqual(result.status, "empty")

    def test_unknown_agent_is_rejected(self):
        result = validate_agent_output("unknown", {"ticker": "INFY"})
        self.assertFalse(result.is_valid)
        self.assertEqual(result.status, "unknown_agent")

    def test_invalid_json_is_rejected(self):
        result = validate_agent_output("technical", "{invalid json}")
        self.assertFalse(result.is_valid)
        self.assertEqual(result.status, "invalid")

    def test_invalid_technical_signal_is_rejected(self):
        result = validate_agent_output("technical", {"ticker": "INFY", "signal": "wrong_value"})
        self.assertFalse(result.is_valid)
        self.assertEqual(result.status, "invalid")

    def test_valid_technical_schema_non_strict(self):
        result = validate_agent_output("technical", '{"ticker": "INFY", "signal": "insufficient_data"}')
        self.assertTrue(result.is_valid)
        self.assertEqual(result.status, "valid")

    def test_all_four_agents_registered(self):
        for agent in ("fundamental", "technical", "news", "risk"):
            self.assertIn(agent, AGENT_RESPONSE_SCHEMAS)

    # ── Prem's Module 7 semantic validation tests (A13–A21) ───────────────────
    def test_ticker_mismatch_is_rejected(self):
        res = validate_agent_output(
            "fundamental",
            {"ticker": "TCS", "revenue": 1000.0},
            expected_ticker="INFY",
        )
        self.assertFalse(res.is_valid)
        self.assertEqual(res.status, "invalid")
        self.assertTrue(any("Ticker mismatch" in e for e in res.errors))

        # Exchange suffix normalization: INFY.NS matches INFY
        ok = validate_agent_output(
            "fundamental",
            {"ticker": "INFY.NS", "revenue": 1000.0},
            expected_ticker="INFY",
        )
        self.assertTrue(ok.is_valid)

    def test_nan_and_out_of_range_values_rejected(self):
        nan_res = validate_agent_output(
            "fundamental",
            {"ticker": "INFY", "revenue": float("nan")},
        )
        self.assertFalse(nan_res.is_valid)
        self.assertEqual(nan_res.status, "invalid")

        rsi_res = validate_agent_output(
            "technical",
            {"ticker": "INFY", "signal": "bullish", "rsi": 145.0},
        )
        self.assertFalse(rsi_res.is_valid)
        self.assertEqual(rsi_res.status, "invalid")

        dd_res = validate_agent_output(
            "risk",
            {"ticker": "INFY", "risk_level": "high", "maximum_drawdown": 0.9},
        )
        self.assertTrue(dd_res.is_valid)

    def test_strict_semantic_rejects_insufficient_outputs_and_preserves_warnings(self):
        # Fundamental with only ticker -> incomplete
        fund_res = validate_agent_output(
            "fundamental",
            {
                "ticker": "INFY",
                "warnings": ["Missing balance sheet"],
                "data_limitations": ["Revenue unavailable"],
            },
            strict_semantic=True,
        )
        self.assertFalse(fund_res.is_valid)
        self.assertEqual(fund_res.status, "incomplete")
        self.assertEqual(fund_res.warnings, ["Missing balance sheet"])
        self.assertEqual(fund_res.data_limitations, ["Revenue unavailable"])

        # Technical insufficient_data -> incomplete
        tech_res = validate_agent_output(
            "technical",
            {"ticker": "INFY", "signal": "insufficient_data"},
            strict_semantic=True,
        )
        self.assertFalse(tech_res.is_valid)
        self.assertEqual(tech_res.status, "incomplete")

        # News zero articles -> incomplete
        news_res = validate_agent_output(
            "news",
            {
                "ticker": "INFY",
                "overall_sentiment": "insufficient_data",
                "total_articles": 0,
                "positive_count": 0,
                "negative_count": 0,
                "neutral_count": 0,
            },
            strict_semantic=True,
        )
        self.assertFalse(news_res.is_valid)
        self.assertEqual(news_res.status, "incomplete")

    def test_invalid_news_url_rejected(self):
        res = validate_agent_output(
            "news",
            {
                "ticker": "INFY",
                "overall_sentiment": "positive",
                "total_articles": 1,
                "positive_count": 1,
                "negative_count": 0,
                "neutral_count": 0,
                "articles": [
                    {
                        "headline": "Infosys wins deal",
                        "source": "Reuters",
                        "published_at": "2026-12-01",
                        "url": "not-a-valid-url",
                    }
                ],
            },
            strict_semantic=True,
        )
        self.assertFalse(res.is_valid)
        self.assertEqual(res.status, "invalid")

    def test_validate_supervisor_handoff(self):
        bad = validate_supervisor_handoff({})
        self.assertFalse(bad.is_valid)

        good = validate_supervisor_handoff(
            {
                "ticker": "INFY",
                "workflow_status": "completed",
                "agents_completed": ["fundamental", "technical"],
                "agents_failed": [],
                "conflicting_findings": [],
                "warnings": [],
                "data_limitations": [],
            }
        )
        self.assertTrue(good.is_valid)


if __name__ == "__main__":
    unittest.main()
