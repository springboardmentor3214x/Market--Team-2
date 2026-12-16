import unittest
import uuid
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.crud.crud_module3 import get_report_by_task, get_research_task
from backend.app.crud.crud_user import create_user
from backend.app.db.session import Base
from backend.app.schemas.fundamental import FundamentalAnalysisResponse
from backend.app.schemas.news import NewsAnalysisResponse, NewsArticle
from backend.app.schemas.risk import RiskAnalysisResponse
from backend.app.schemas.supervisor import SupervisorResearchRequest
from backend.app.schemas.technical import TechnicalAnalysisResponse
from backend.app.services.news_agent import news_agent
from backend.app.services.supervisor_agent import supervisor_agent
from backend.app.supervisor.nodes import create_supervisor_workflow
from backend.app.supervisor.validators import (
    extract_agent_warnings,
    is_incomplete_agent_output,
    validate_agent_output as validate_mahveen_contract,
)
from backend.tests.test_supervisor_integration import _make_shared_context, _sample_articles


class TestUnifiedSupervisorPackage(unittest.TestCase):
    def test_request_accepts_both_prem_and_mahveen_field_names(self):
        req_prem = SupervisorResearchRequest(ticker="INFY", market="NSE", period="6mo")
        req_mahveen = SupervisorResearchRequest(
            ticker_symbol="TCS", market="NSE", requested_period="1y"
        )
        self.assertEqual((req_prem.ticker, req_prem.period), ("INFY", "6mo"))
        self.assertEqual((req_mahveen.ticker, req_mahveen.period), ("TCS", "1y"))

    def test_mahveen_validator_delegates_to_semantic_validator(self):
        # Compatible suffix (.NS vs bare) accepted and returns validated dict
        valid_fund = FundamentalAnalysisResponse(
            ticker="INFY.NS",
            company_name="Infosys Limited",
            signal="STRONG",
            revenue=180000.0,
            net_income=28000.0,
            roe=21.5,
        )
        validated = validate_mahveen_contract("fundamental", valid_fund, "INFY")
        self.assertEqual(validated["ticker"], "INFY.NS")

        # Cross-exchange mismatch rejected with ValueError
        with self.assertRaises(ValueError):
            validate_mahveen_contract(
                "fundamental",
                {"ticker": "INFY.BO", "revenue": 1000.0},
                "INFY.NS",
            )

        # Incompatible NaN rejected with ValueError
        with self.assertRaises(ValueError):
            validate_mahveen_contract(
                "technical",
                {"ticker": "INFY", "sma": float("nan"), "signal": "bullish"},
                "INFY",
            )

        # Incomplete output helper
        self.assertTrue(
            is_incomplete_agent_output(
                "technical", {"ticker": "INFY", "signal": "insufficient_data"}
            )
        )
        self.assertEqual(
            extract_agent_warnings({"warnings": ["W1", "W1"], "data_limitations": ["L1"]}),
            ["W1", "L1"],
        )

    def test_create_supervisor_workflow_direct_and_persists_research_report(self):
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        db = SessionLocal()
        try:
            user = create_user(db, email="team@example.com", password_hash="hashed_pw")
            ctx = _make_shared_context("INFY", "Infosys Limited", trend="up")

            with patch.object(news_agent, "fetch_live_news", return_value=_sample_articles("positive")):
                res = supervisor_agent.orchestrate(
                    SupervisorResearchRequest(
                        ticker_symbol="INFY",
                        company_name="Infosys Limited",
                        market="NSE",
                        requested_period="6mo",
                    ),
                    db=db,
                    user_id=user.user_id,
                    shared_context_override=ctx,
                )

            self.assertEqual(res.workflow_status, "completed")
            self.assertEqual(res.final_status, "COMPLETED")
            self.assertIsNotNone(res.summary)
            self.assertIn("agents", res.report)
            self.assertTrue(res.ready_for_report)

            task_uuid = uuid.UUID(res.task_id)
            task_row = get_research_task(db, task_uuid)
            self.assertEqual(task_row.status.value, "COMPLETED")

            report_row = get_report_by_task(db, task_uuid)
            self.assertIsNotNone(report_row)
            self.assertEqual(report_row.report_content["final_status"], "COMPLETED")
            self.assertIn("fundamental", report_row.report_content["agents"])

            # Verify create_supervisor_workflow compiles and executes directly as well
            runners = {
                "technical": lambda s: TechnicalAnalysisResponse(
                    ticker=s["ticker"],
                    sma=1500.0,
                    ema=1510.0,
                    rsi=55.0,
                    macd=4.0,
                    macd_signal=3.0,
                    historical_volatility=16.0,
                    signal="bullish",
                ),
            }
            graph = create_supervisor_workflow(agent_runners=runners)
            direct_state = graph.invoke(
                {
                    "ticker": "INFY",
                    "market": "NSE",
                    "period": "6mo",
                    "requested_agents": ["technical"],
                    "max_retries": 0,
                    "execution_trace": [],
                }
            )
            self.assertEqual(direct_state["final_status"], "COMPLETED")
            self.assertEqual(direct_state["report_completeness"], "complete_selective")
        finally:
            db.close()
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
