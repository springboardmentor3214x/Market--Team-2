import unittest
from unittest.mock import patch

from backend.main import app
from backend.app.routers.supervisor import (
    get_supervisor_graph,
    run_supervised_research,
    run_supervised_research_by_ticker,
)
from backend.app.schemas.fundamental import FundamentalAnalysisResponse
from backend.app.schemas.news import NewsAnalysisResponse
from backend.app.schemas.risk import RiskAnalysisResponse
from backend.app.schemas.supervisor import SupervisorResearchRequest
from backend.app.schemas.technical import TechnicalAnalysisResponse
from backend.app.services.supervisor_agent import SupervisorAgentService, supervisor_agent


def _build_mock_runners(
    ticker: str,
    company_name: str,
    tech_signal: str = "bullish",
    fund_signal: str = "STRONG",
    news_sentiment: str = "positive",
    risk_level: str = "moderate",
):
    return {
        "fundamental": lambda state: FundamentalAnalysisResponse(
            ticker=state["ticker"],
            company_name=company_name,
            signal=fund_signal,
            roe=22.5,
            pe_ratio=24.0,
            pb_ratio=6.2,
            profitability_summary=f"{company_name} maintains healthy margins.",
        ),
        "technical": lambda state: TechnicalAnalysisResponse(
            ticker=state["ticker"],
            sma=1500.0,
            ema=1515.0,
            rsi=58.0,
            macd=12.4,
            macd_signal=9.1,
            historical_volatility=18.2,
            signal=tech_signal,  # type: ignore[arg-type]
            explanation="Historical indicators analyzed.",
        ),
        "news": lambda state: NewsAnalysisResponse(
            ticker=state["ticker"],
            company_name=company_name,
            overall_sentiment=news_sentiment,  # type: ignore[arg-type]
            sentiment_score=0.45 if news_sentiment == "positive" else -0.45,
            total_articles=3,
            positive_count=3 if news_sentiment == "positive" else 0,
            negative_count=3 if news_sentiment == "negative" else 0,
            neutral_count=0,
            summary=f"Analyzed verified financial news for {company_name}.",
        ),
        "risk": lambda state: RiskAnalysisResponse(
            ticker=state["ticker"],
            company_name=company_name,
            risk_level=risk_level,  # type: ignore[arg-type]
            historical_volatility=18.2,
            maximum_drawdown=0.11,
            explanation="Historical risk assessed.",
        ),
    }


class TestSupervisorAgentModule7(unittest.TestCase):
    def setUp(self):
        self.service = SupervisorAgentService()

    def test_orchestrate_two_companies_full_workflow(self):
        companies = [
            ("INFY", "Infosys Limited"),
            ("AAPL", "Apple Inc."),
        ]
        for ticker, company_name in companies:
            req = SupervisorResearchRequest(ticker=ticker, company_name=company_name)
            res = self.service.orchestrate(
                req,
                agent_runners=_build_mock_runners(ticker, company_name),
            )
            self.assertEqual(res.ticker, ticker)
            self.assertEqual(res.company_name, company_name)
            self.assertEqual(res.workflow_status, "completed")
            self.assertTrue(res.ready_for_report)
            self.assertIsNotNone(res.fundamental)
            self.assertIsNotNone(res.technical)
            self.assertIsNotNone(res.news)
            self.assertIsNotNone(res.risk)
            for ag in ("fundamental", "technical", "news", "risk"):
                self.assertEqual(res.agent_statuses[ag].status, "completed")
                self.assertEqual(res.agent_statuses[ag].validation_status, "valid")
            self.assertEqual(
                res.report_handoff_payload["agents_completed"],
                ["fundamental", "technical", "news", "risk"],
            )
            self.assertTrue(any("supervisor_plan" in step for step in res.execution_trace))
            self.assertTrue(any("supervisor_finalize" in step for step in res.execution_trace))

    def test_bounded_retry_recovers_transient_failure(self):
        attempts = {"news": 0}
        runners = _build_mock_runners("INFY", "Infosys Limited")

        def flaky_news(state):
            attempts["news"] += 1
            if attempts["news"] == 1:
                raise RuntimeError("Temporary RSS timeout")
            return NewsAnalysisResponse(
                ticker=state["ticker"],
                company_name="Infosys Limited",
                overall_sentiment="neutral",
                sentiment_score=0.0,
                total_articles=1,
                positive_count=0,
                negative_count=0,
                neutral_count=1,
            )

        runners["news"] = flaky_news

        res = self.service.orchestrate(
            SupervisorResearchRequest(ticker="INFY", max_retries=1),
            agent_runners=runners,
        )
        self.assertEqual(attempts["news"], 2)
        self.assertEqual(res.agent_statuses["news"].attempts, 2)
        self.assertEqual(res.agent_statuses["news"].status, "completed")
        self.assertEqual(res.workflow_status, "completed")
        self.assertTrue(any("retry 1/1" in step for step in res.execution_trace))

    def test_repeated_failure_after_max_retries_sets_partial_and_no_fake_data(self):
        runners = _build_mock_runners("TCS", "Tata Consultancy Services")

        def broken_news(state):
            raise ConnectionError("News provider unreachable")

        runners["news"] = broken_news

        res = self.service.orchestrate(
            SupervisorResearchRequest(ticker="TCS", max_retries=1),
            agent_runners=runners,
        )
        self.assertEqual(res.workflow_status, "partial")
        self.assertTrue(res.ready_for_report)
        self.assertEqual(res.agent_statuses["news"].status, "failed")
        self.assertEqual(res.agent_statuses["news"].attempts, 2)
        self.assertIsNone(res.news)
        self.assertTrue(any("News agent failed" in w for w in res.warnings))
        self.assertTrue(
            any("did not fabricate missing data" in lim for lim in res.data_limitations)
        )

    def test_invalid_output_rejected_by_validator_and_retried(self):
        runners = _build_mock_runners("IBM", "IBM")
        runners["technical"] = lambda state: {
            "ticker": "IBM",
            "signal": "INVALID_SIGNAL",
        }

        res = self.service.orchestrate(
            SupervisorResearchRequest(ticker="IBM", max_retries=1),
            agent_runners=runners,
        )
        self.assertEqual(res.workflow_status, "partial")
        self.assertEqual(res.agent_statuses["technical"].status, "failed")
        self.assertEqual(res.agent_statuses["technical"].validation_status, "invalid")
        self.assertEqual(res.agent_statuses["technical"].attempts, 2)
        self.assertIsNone(res.technical)

    def test_cross_agent_conflict_detection(self):
        runners = _build_mock_runners(
            "INFY",
            "Infosys Limited",
            tech_signal="bullish",
            fund_signal="WEAK",
            news_sentiment="negative",
        )
        res = self.service.orchestrate(
            SupervisorResearchRequest(ticker="INFY"),
            agent_runners=runners,
        )
        self.assertEqual(res.workflow_status, "completed")
        self.assertTrue(
            any("Technical vs. Fundamental conflict" in c for c in res.conflicting_findings)
        )
        self.assertTrue(
            any("Technical vs. News conflict" in c for c in res.conflicting_findings)
        )

    def test_selective_agent_execution(self):
        runners = _build_mock_runners("AAPL", "Apple Inc.")
        res = self.service.orchestrate(
            SupervisorResearchRequest(ticker="AAPL", agents=["fundamental", "news"]),
            agent_runners=runners,
        )
        self.assertEqual(res.workflow_status, "completed")
        self.assertEqual(res.agent_statuses["fundamental"].status, "completed")
        self.assertEqual(res.agent_statuses["news"].status, "completed")
        self.assertEqual(res.agent_statuses["technical"].status, "skipped")
        self.assertEqual(res.agent_statuses["risk"].status, "skipped")

    def test_supervisor_fastapi_endpoints(self):
        route_paths = {route.path for route in app.routes}
        self.assertIn("/supervisor/graph", route_paths)
        self.assertIn("/supervisor/research", route_paths)
        self.assertIn("/supervisor/research/{ticker}", route_paths)

        graph_data = get_supervisor_graph()
        self.assertIn("supervisor_plan", graph_data["nodes"])
        self.assertIn("supervisor_validate_and_route", graph_data["nodes"])

        mock_runners = _build_mock_runners("INFY", "Infosys Limited")
        mock_res = self.service.orchestrate(
            SupervisorResearchRequest(ticker="INFY", company_name="Infosys Limited"),
            agent_runners=mock_runners,
        )
        with patch.object(supervisor_agent, "orchestrate", return_value=mock_res):
            post_res = run_supervised_research(
                SupervisorResearchRequest(ticker="INFY", company_name="Infosys Limited"),
                db=None,
            )
            self.assertEqual(post_res.workflow_status, "completed")

            get_res = run_supervised_research_by_ticker(
                ticker="INFY",
                company_name="Infosys Limited",
                period="6mo",
                max_retries=1,
                db=None,
            )
            self.assertEqual(get_res.ticker, "INFY")
            self.assertTrue(get_res.ready_for_report)


if __name__ == "__main__":
    unittest.main()
