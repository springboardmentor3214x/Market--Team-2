import datetime as dt
import math
import unittest
import uuid
from typing import Any, Dict, List
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.security import create_access_token
from backend.app.crud.crud_module3 import (
    get_all_agent_results_for_task,
    get_research_task,
)
from backend.app.crud.crud_user import create_user
from backend.app.db.session import Base, get_db
from backend.app.models.research_models import AgentStatus, SourceDocument, TaskStatus
from backend.app.schemas.news import NewsArticle
from backend.app.schemas.supervisor import SupervisorResearchRequest
from backend.app.services.news_agent import news_agent
from backend.app.services.supervisor_agent import (
    PermanentAgentError,
    SupervisorAgentService,
)
from backend.app.services.supervisor_market_context import SharedMarketContext
from backend.main import app


def _make_price_series(days: int = 60, trend: str = "up") -> List[Dict[str, Any]]:
    """Generates deterministic valid OHLCV bars ending at today's UTC date."""
    today = dt.datetime.now(dt.timezone.utc).date()
    start = today - dt.timedelta(days=days - 1)
    rows: List[Dict[str, Any]] = []
    price = 1400.0 if trend == "up" else 1600.0
    for i in range(days):
        step = 4.0 if trend == "up" else -4.0
        # Add small oscillation so volatility & indicators remain realistic
        osc = 2.5 if i % 2 == 0 else -1.0
        close = round(max(50.0, price + step * i + osc), 2)
        rows.append(
            {
                "date": (start + dt.timedelta(days=i)).isoformat(),
                "open": round(close - 2.0, 2),
                "high": round(close + 6.0, 2),
                "low": round(close - 6.0, 2),
                "close": close,
                "volume": 1_250_000 + i * 5000,
            }
        )
    return rows


def _make_shared_context(
    ticker: str = "INFY",
    company_name: str = "Infosys Limited",
    trend: str = "up",
    weak_fundamentals: bool = False,
) -> SharedMarketContext:
    if weak_fundamentals:
        income_periods = [
            ("2026-03-31", {"Total Revenue": 140000.0, "Net Income": 3500.0}),
            ("2025-03-31", {"Total Revenue": 165000.0, "Net Income": 15000.0}),
        ]
        balance_periods = [
            (
                "2026-03-31",
                {"Total Assets": 180000.0, "Total Debt": 120000.0, "Stockholders Equity": 60000.0},
            )
        ]
        pe_ratio = 38.0
    else:
        income_periods = [
            ("2026-03-31", {"Total Revenue": 180000.0, "Net Income": 28000.0}),
            ("2025-03-31", {"Total Revenue": 160000.0, "Net Income": 24000.0}),
        ]
        balance_periods = [
            (
                "2026-03-31",
                {"Total Assets": 200000.0, "Total Debt": 20000.0, "Stockholders Equity": 130000.0},
            )
        ]
        pe_ratio = 24.5

    return SharedMarketContext(
        requested_ticker=ticker,
        bare_ticker=ticker,
        yf_symbol=f"{ticker}.NS",
        market="NSE",
        period="6mo",
        company_name=company_name,
        sector="Information Technology",
        industry="IT Services",
        currency="INR",
        data_source="yfinance",
        pe_ratio=pe_ratio,
        pb_ratio=6.1,
        market_cap=7_500_000_000_000.0,
        income_periods=income_periods,
        balance_periods=balance_periods,
        historical_prices=_make_price_series(60, trend=trend),
        data_sources=["yfinance", "PostgreSQL/SQLite"],
    )


def _sample_articles(sentiment_flavor: str = "positive") -> List[NewsArticle]:
    recent_date = (dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=2)).isoformat()
    if sentiment_flavor == "negative":
        return [
            NewsArticle(
                headline="Infosys faces client spending slowdown, guidance cut, and margin decline",
                source="Reuters",
                published_at=recent_date,
                url="https://www.reuters.com/technology/infosys-guidance-cut",
            ),
            NewsArticle(
                headline="Infosys hit by regulatory probe and executive resignation concerns",
                source="Financial Times",
                published_at=recent_date,
                url="https://www.ft.com/content/infosys-risk-update",
            ),
        ]
    return [
        NewsArticle(
            headline="Infosys wins major AI cloud transformation deal and beats revenue growth outlook",
            source="Reuters",
            published_at=recent_date,
            url="https://www.reuters.com/technology/infosys-ai-deal",
        ),
        NewsArticle(
            headline="Infosys board approves strong quarterly dividend and expansion partnership",
            source="Business Standard",
            published_at=recent_date,
            url="https://www.business-standard.com/companies/infosys-dividend",
        ),
    ]


class TestSupervisorMember4Integration(unittest.TestCase):
    """Member 4 integration suite covering real agent execution, error handling, DB persistence, and PDF Section 8 scenarios."""

    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = self.SessionLocal()
        self.user = create_user(
            self.db,
            email="nisheeth@example.com",
            password_hash="hashed_pw",
        )
        self.other_user = create_user(
            self.db,
            email="other@example.com",
            password_hash="hashed_pw_2",
        )
        self.service = SupervisorAgentService()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_scenario_1_all_four_real_agents_succeed_and_persist(self):
        """PDF Scenario 1: All 4 real agent wrappers execute end-to-end and persist to DB."""
        ctx = _make_shared_context("INFY", "Infosys Limited", trend="up")

        with patch.object(news_agent, "fetch_live_news", return_value=_sample_articles("positive")):
            res = self.service.orchestrate(
                SupervisorResearchRequest(ticker="INFY", company_name="Infosys Limited", market="NSE"),
                db=self.db,
                user_id=self.user.user_id,
                shared_context_override=ctx,
            )

        self.assertEqual(res.workflow_status, "completed")
        self.assertEqual(res.report_completeness, "complete_full")
        self.assertTrue(res.ready_for_report)
        self.assertIsNotNone(res.task_id)

        for ag in ("fundamental", "technical", "news", "risk"):
            self.assertEqual(res.agent_statuses[ag].status, "completed")
            self.assertEqual(res.agent_statuses[ag].validation_status, "valid")
            self.assertEqual(res.agent_statuses[ag].attempts, 1)

        self.assertIsNotNone(res.fundamental)
        self.assertIsNotNone(res.technical)
        self.assertIsNotNone(res.news)
        self.assertIsNotNone(res.risk)

        task_uuid = uuid.UUID(res.task_id)
        task_row = get_research_task(self.db, task_uuid)
        self.assertIsNotNone(task_row)
        self.assertEqual(task_row.status, TaskStatus.COMPLETED)
        self.assertIsNone(task_row.error_message)

        agent_rows = get_all_agent_results_for_task(self.db, task_uuid)
        self.assertEqual(len(agent_rows), 4)
        self.assertTrue(all(row.status == AgentStatus.COMPLETED for row in agent_rows))

        source_rows = self.db.query(SourceDocument).filter(SourceDocument.task_id == task_uuid).all()
        self.assertEqual(len(source_rows), 2)

    def test_scenario_2_news_agent_fails_once_then_retries_and_succeeds(self):
        """PDF Scenario 2: News Agent fails once with transient TimeoutError, retries, and succeeds."""
        ctx = _make_shared_context("INFY", "Infosys Limited", trend="up")
        call_count = {"n": 0}

        def flaky_fetch(*args, **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise TimeoutError("Temporary RSS gateway timeout")
            return _sample_articles("positive")

        with patch.object(news_agent, "fetch_live_news", side_effect=flaky_fetch):
            res = self.service.orchestrate(
                SupervisorResearchRequest(
                    ticker="INFY",
                    company_name="Infosys Limited",
                    market="NSE",
                    max_retries=2,
                ),
                db=self.db,
                user_id=self.user.user_id,
                shared_context_override=ctx,
            )

        self.assertEqual(call_count["n"], 2)
        self.assertEqual(res.workflow_status, "completed")
        self.assertEqual(res.agent_statuses["news"].attempts, 2)
        self.assertEqual(res.agent_statuses["news"].status, "completed")

        task_uuid = uuid.UUID(res.task_id)
        task_row = get_research_task(self.db, task_uuid)
        self.assertEqual(task_row.status, TaskStatus.COMPLETED)
        source_rows = self.db.query(SourceDocument).filter(SourceDocument.task_id == task_uuid).all()
        self.assertEqual(len(source_rows), 2)

    def test_scenario_3_news_agent_fails_repeatedly_marks_unavailable_and_continues(self):
        """PDF Scenario 3: News Agent exhausts retries, marks news unavailable, others continue."""
        ctx = _make_shared_context("INFY", "Infosys Limited", trend="up")

        with patch.object(
            news_agent,
            "fetch_live_news",
            side_effect=ConnectionError("News provider unreachable"),
        ):
            res = self.service.orchestrate(
                SupervisorResearchRequest(
                    ticker="INFY",
                    company_name="Infosys Limited",
                    market="NSE",
                    max_retries=2,
                ),
                db=self.db,
                user_id=self.user.user_id,
                shared_context_override=ctx,
            )

        self.assertEqual(res.workflow_status, "partial")
        self.assertEqual(res.report_completeness, "partial")
        self.assertTrue(res.ready_for_report)
        self.assertEqual(res.agent_statuses["news"].status, "failed")
        self.assertEqual(res.agent_statuses["news"].attempts, 3)
        self.assertIsNone(res.news)
        for ag in ("fundamental", "technical", "risk"):
            self.assertEqual(res.agent_statuses[ag].status, "completed")
        self.assertTrue(any("News analysis unavailable" in lim for lim in res.data_limitations))

        task_uuid = uuid.UUID(res.task_id)
        task_row = get_research_task(self.db, task_uuid)
        self.assertEqual(task_row.status, TaskStatus.PARTIAL)
        self.assertIn("news", task_row.error_message or "")

    def test_scenario_4_agent_returns_empty_output_flagged_and_rejected(self):
        """PDF Scenario 4: Empty output ({} or None) is rejected as incomplete, never marked valid."""
        for empty_payload in ({}, None):
            runners = {
                "fundamental": lambda state, p=empty_payload: p,
                "technical": lambda state: {
                    "ticker": state["ticker"],
                    "sma": 1500.0,
                    "ema": 1510.0,
                    "rsi": 55.0,
                    "macd": 5.0,
                    "macd_signal": 3.0,
                    "signal": "bullish",
                    "explanation": "Technical indicators evaluated.",
                },
                "news": lambda state: {
                    "ticker": state["ticker"],
                    "overall_sentiment": "neutral",
                    "sentiment_score": 0.0,
                    "total_articles": 0,
                    "summary": "No material news events found.",
                },
                "risk": lambda state: {
                    "ticker": state["ticker"],
                    "risk_level": "moderate",
                    "historical_volatility": 16.0,
                    "maximum_drawdown": 0.1,
                    "explanation": "Risk evaluated.",
                },
            }
            res = self.service.orchestrate(
                SupervisorResearchRequest(ticker="INFY", max_retries=1),
                db=self.db,
                user_id=self.user.user_id,
                agent_runners=runners,
            )
            self.assertEqual(res.workflow_status, "partial")
            self.assertEqual(res.agent_statuses["fundamental"].status, "failed")
            self.assertEqual(res.agent_statuses["fundamental"].validation_status, "empty")
            self.assertIsNone(res.fundamental)
            self.assertEqual(res.agent_statuses["technical"].status, "completed")
            agent_rows = {
                r.agent_name.value: r
                for r in get_all_agent_results_for_task(self.db, uuid.UUID(res.task_id))
            }
            self.assertEqual(agent_rows["fundamental"].status, AgentStatus.FAILED)
            self.assertIsNone(agent_rows["fundamental"].output_json)

    def test_scenario_5_agent_returns_invalid_structure_rejected(self):
        """PDF Scenario 5: Invalid structure (NaN / invalid signal / missing fields) is rejected."""
        runners = {
            "fundamental": lambda state: {
                "ticker": state["ticker"],
                "signal": "STRONG",
                "revenue": 100000.0,
                "net_income": 15000.0,
                "profitability_summary": "Healthy profitability.",
            },
            "technical": lambda state: {
                "ticker": state["ticker"],
                "signal": "bullish",
                "sma": math.nan,  # Invalid non-finite number
                "explanation": "Bad numeric output.",
            },
            "news": lambda state: {
                "ticker": state["ticker"],
                "overall_sentiment": "neutral",
                "sentiment_score": 0.0,
                "total_articles": 0,
                "summary": "No news events.",
            },
            "risk": lambda state: {
                "ticker": state["ticker"],
                "risk_level": "moderate",
                "historical_volatility": 15.0,
                "maximum_drawdown": 0.08,
                "explanation": "Risk evaluated.",
            },
        }
        res = self.service.orchestrate(
            SupervisorResearchRequest(ticker="INFY", max_retries=1),
            db=self.db,
            user_id=self.user.user_id,
            agent_runners=runners,
        )
        self.assertEqual(res.workflow_status, "partial")
        self.assertEqual(res.agent_statuses["technical"].status, "failed")
        self.assertEqual(res.agent_statuses["technical"].validation_status, "invalid")
        self.assertIsNone(res.technical)
        agent_rows = {
            r.agent_name.value: r
            for r in get_all_agent_results_for_task(self.db, uuid.UUID(res.task_id))
        }
        self.assertEqual(agent_rows["technical"].status, AgentStatus.FAILED)
        self.assertIsNone(agent_rows["technical"].output_json)

    def test_scenario_6_agents_have_conflicting_findings_preserved_for_review(self):
        """PDF Scenario 6: Conflicting real-agent findings are preserved and surfaced in conflicts."""
        # Weak/declining fundamentals + bullish 60-day trend + negative news
        ctx = _make_shared_context("INFY", "Infosys Limited", trend="up", weak_fundamentals=True)

        with patch.object(news_agent, "fetch_live_news", return_value=_sample_articles("negative")):
            res = self.service.orchestrate(
                SupervisorResearchRequest(ticker="INFY", company_name="Infosys Limited", market="NSE"),
                db=self.db,
                user_id=self.user.user_id,
                shared_context_override=ctx,
            )

        self.assertEqual(res.workflow_status, "completed")
        self.assertIsNotNone(res.fundamental)
        self.assertIsNotNone(res.technical)
        self.assertIsNotNone(res.news)
        self.assertGreater(len(res.conflicting_findings), 0)
        self.assertEqual(res.report_handoff_payload["conflicting_findings"], res.conflicting_findings)

    def test_scenario_7_permanent_unavailable_agent_skips_retries_and_others_continue(self):
        """PDF Scenario 7: Permanent error does not waste retries; remaining agents still complete."""
        attempts = {"risk": 0}
        ctx = _make_shared_context("INFY", "Infosys Limited", trend="up")

        def permanent_fail_risk(_state):
            attempts["risk"] += 1
            raise PermanentAgentError("Risk configuration missing permanently")

        runners = {
            "risk": permanent_fail_risk,
        }
        # Only risk is overridden; fundamental/technical/news use real wrappers via ctx
        with patch.object(news_agent, "fetch_live_news", return_value=_sample_articles("positive")):
            res = self.service.orchestrate(
                SupervisorResearchRequest(
                    ticker="INFY",
                    company_name="Infosys Limited",
                    market="NSE",
                    max_retries=2,
                ),
                db=self.db,
                user_id=self.user.user_id,
                agent_runners=runners,
                shared_context_override=ctx,
            )

        self.assertEqual(attempts["risk"], 1)  # Must fail fast without retrying permanent errors
        self.assertEqual(res.agent_statuses["risk"].attempts, 1)
        self.assertEqual(res.agent_statuses["risk"].status, "failed")
        self.assertEqual(res.workflow_status, "partial")
        for ag in ("fundamental", "technical", "news"):
            self.assertEqual(res.agent_statuses[ag].status, "completed")

    def test_http_endpoints_api_research_and_status_with_auth_and_isolation(self):
        """End-to-end FastAPI TestClient verification for POST /api/research & GET /api/research/{task_id}/status."""
        def override_get_db():
            db_session = self.SessionLocal()
            try:
                yield db_session
            finally:
                db_session.close()

        app.dependency_overrides[get_db] = override_get_db
        ctx = _make_shared_context("INFY", "Infosys Limited", trend="up")
        token_a = create_access_token(str(self.user.user_id))
        token_b = create_access_token(str(self.other_user.user_id))

        try:
            with TestClient(app) as client:
                # 1. Unauthenticated request must return 401
                unauth_resp = client.post(
                    "/api/research",
                    json={"company_name": "Infosys", "ticker": "INFY", "market": "NSE"},
                )
                self.assertEqual(unauth_resp.status_code, 401)

                # 2. Authenticated POST /api/research with real agent wrappers
                with patch(
                    "backend.app.services.supervisor_agent.fetch_shared_market_context",
                    return_value=ctx,
                ), patch.object(
                    news_agent,
                    "fetch_live_news",
                    return_value=_sample_articles("positive"),
                ):
                    ok_resp = client.post(
                        "/api/research",
                        headers={"Authorization": f"Bearer {token_a}"},
                        json={"company_name": "Infosys Limited", "ticker": "INFY", "market": "NSE"},
                    )

                self.assertEqual(ok_resp.status_code, 200)
                body = ok_resp.json()
                self.assertEqual(body["workflow_status"], "completed")
                self.assertTrue(body["ready_for_report"])
                task_id = body["task_id"]
                self.assertIsNotNone(task_id)

                # 3. Owner can poll GET /api/research/{task_id}/status
                status_resp = client.get(
                    f"/api/research/{task_id}/status",
                    headers={"Authorization": f"Bearer {token_a}"},
                )
                self.assertEqual(status_resp.status_code, 200)
                status_body = status_resp.json()
                self.assertEqual(status_body["status"], "COMPLETED")
                self.assertEqual(len(status_body["agents"]), 4)

                # 4. Different user gets 403 Forbidden
                forbidden_resp = client.get(
                    f"/api/research/{task_id}/status",
                    headers={"Authorization": f"Bearer {token_b}"},
                )
                self.assertEqual(forbidden_resp.status_code, 403)
        finally:
            app.dependency_overrides.pop(get_db, None)
