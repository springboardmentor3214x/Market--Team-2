
import datetime as dt
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import settings
from backend.app.core.deps import get_current_user
from backend.app.core.security import create_access_token
from backend.app.crud.crud_module3 import (
    bulk_save_source_documents,
    get_all_agent_results_for_task,
    get_research_task,
)
from backend.app.crud.crud_user import create_user
from backend.app.db.session import Base
from backend.app.models.research_models import SourceDocument
from backend.app.routers.supervisor import (
    get_supervised_task_history,
    get_supervised_task_status,
    get_supervisor_graph,
    run_supervised_research,
    run_supervised_research_by_ticker,
    start_supervised_research_async,
)
from backend.app.schemas.fundamental import FundamentalAnalysisResponse
from backend.app.schemas.news import NewsAnalysisResponse, NewsArticle
from backend.app.schemas.risk import RiskAnalysisResponse
from backend.app.schemas.supervisor import SupervisorResearchRequest
from backend.app.schemas.technical import TechnicalAnalysisResponse
from backend.app.services.supervisor_agent import SupervisorAgentService, supervisor_agent
from backend.app.services.supervisor_market_context import (
    SharedMarketContext,
    filter_prices_by_period,
    resolve_ticker_and_market,
)
from backend.app.services.supervisor_persistence import (
    PersistenceError,
    TaskConflictError,
    ensure_task_for_user,
    record_agent_state,
)
from backend.app.validators.agent_output_validator import validate_agent_output
from backend.main import app


def _build_mock_runners(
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
            revenue=150000.0,
            net_income=25000.0,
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
            total_articles=1,
            positive_count=1 if news_sentiment == "positive" else 0,
            negative_count=1 if news_sentiment == "negative" else 0,
            neutral_count=0,
            articles=[
                NewsArticle(
                    headline=f"{company_name} announces quarterly update",
                    source="Reuters",
                    published_at="2026-12-10",
                    url="https://www.reuters.com/technology/sample-story",
                    sentiment=news_sentiment
                    if news_sentiment in {"positive", "negative", "neutral"}
                    else "neutral",
                )
            ],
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

    def test_security_config_has_no_wildcard_cors_or_hardcoded_api_key(self):
        self.assertNotIn("*", settings.CORS_ORIGINS)
        self.assertNotEqual(settings.ALPHA_VANTAGE_API_KEY, "4QLGLRF2NM5IP9V2")
        self.assertNotEqual(
            settings.SECRET_KEY,
            "market-research-secret-key-32bytes-long-super-secure!",
        )

    def test_empty_agent_selection_rejected_by_schema(self):
        with self.assertRaises(ValidationError):
            SupervisorResearchRequest(ticker="INFY", agents=[])

    def test_market_resolution_and_period_filtering(self):
        bare, yf_sym, mkt = resolve_ticker_and_market("INFY", "NSE")
        self.assertEqual((bare, yf_sym, mkt), ("INFY", "INFY.NS", "NSE"))

        bare_us, yf_us, mkt_us = resolve_ticker_and_market("AAPL", "NASDAQ")
        self.assertEqual((bare_us, yf_us, mkt_us), ("AAPL", "AAPL", "NASDAQ"))

        # F01: Contradictory suffix + market rejected
        with self.assertRaises(ValueError):
            resolve_ticker_and_market("INFY.NS", "BSE")
        with self.assertRaises(ValueError):
            resolve_ticker_and_market("INFY.BO", "NSE")

        today = dt.datetime.now(dt.timezone.utc).date()
        start = today - dt.timedelta(days=119)
        records = [
            {"date": (start + dt.timedelta(days=i)).isoformat(), "close": 100.0 + i}
            for i in range(120)
        ]

        # F02: Future-dated prices must be excluded
        records.append(
            {"date": (today + dt.timedelta(days=10)).isoformat(), "close": 999.0}
        )
        filtered_1mo = filter_prices_by_period(records, "1mo")
        self.assertEqual(len(filtered_1mo), 31)
        self.assertTrue(all(r["close"] != 999.0 for r in filtered_1mo))

        # R08: Stale records older than 6 months are filtered out.
        stale_records = [{"date": "2024-01-10", "close": 100.0}]
        self.assertEqual(filter_prices_by_period(stale_records, "6mo"), [])

    def test_orchestrate_two_companies_full_workflow(self):
        for ticker, company_name in [
            ("INFY", "Infosys Limited"),
            ("AAPL", "Apple Inc."),
        ]:
            req = SupervisorResearchRequest(ticker=ticker, company_name=company_name)
            res = self.service.orchestrate(
                req,
                agent_runners=_build_mock_runners(company_name),
            )
            self.assertEqual(res.ticker, ticker)
            self.assertEqual(res.workflow_status, "completed")
            self.assertEqual(res.report_completeness, "complete_full")
            self.assertTrue(res.ready_for_report)

            for ag in ("fundamental", "technical", "news", "risk"):
                self.assertEqual(res.agent_statuses[ag].status, "completed")
                self.assertEqual(res.agent_statuses[ag].validation_status, "valid")

    def test_bounded_retry_recovers_and_respects_max_retries(self):
        attempts = {"news": 0}
        runners = _build_mock_runners("Infosys Limited")

        def flaky_news(state):
            attempts["news"] += 1
            if attempts["news"] < 3:
                raise TimeoutError("Temporary RSS timeout")
            return _build_mock_runners("Infosys Limited")["news"](state)

        runners["news"] = flaky_news

        res = self.service.orchestrate(
            SupervisorResearchRequest(ticker="INFY", max_retries=2),
            agent_runners=runners,
        )
        self.assertEqual(attempts["news"], 3)
        self.assertEqual(res.agent_statuses["news"].attempts, 3)
        self.assertEqual(res.agent_statuses["news"].status, "completed")

    def test_all_four_agents_fail_returns_failed_and_not_ready(self):
        failing_runners = {
            ag: (lambda _s: (_ for _ in ()).throw(ConnectionError("Offline")))
            for ag in ("fundamental", "technical", "news", "risk")
        }

        res = self.service.orchestrate(
            SupervisorResearchRequest(ticker="INFY", max_retries=0),
            agent_runners=failing_runners,
        )
        self.assertEqual(res.workflow_status, "failed")
        self.assertFalse(res.ready_for_report)

        for ag in ("fundamental", "technical", "news", "risk"):
            self.assertEqual(res.agent_statuses[ag].status, "failed")

    def test_invalid_or_wrong_ticker_rejected_and_retried(self):
        runners = _build_mock_runners("IBM")
        runners["fundamental"] = lambda state: FundamentalAnalysisResponse(
            ticker="TCS",
            revenue=1000.0,
            signal="STRONG",
        )

        res = self.service.orchestrate(
            SupervisorResearchRequest(ticker="IBM", max_retries=1),
            agent_runners=runners,
        )
        self.assertEqual(res.workflow_status, "partial")
        self.assertEqual(res.agent_statuses["fundamental"].status, "failed")
        self.assertEqual(res.agent_statuses["fundamental"].attempts, 2)
        self.assertIsNone(res.fundamental)

    def test_cross_agent_conflict_detection(self):
        runners = _build_mock_runners(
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
            any("Technical vs. Fundamental" in c for c in res.conflicting_findings)
        )
        self.assertTrue(
            any("Technical vs. News" in c for c in res.conflicting_findings)
        )

    def test_selective_agent_execution(self):
        runners = _build_mock_runners("Apple Inc.")
        res = self.service.orchestrate(
            SupervisorResearchRequest(ticker="AAPL", agents=["fundamental", "news"]),
            agent_runners=runners,
        )

        self.assertEqual(res.agent_statuses["fundamental"].status, "completed")
        self.assertEqual(res.agent_statuses["news"].status, "completed")
        self.assertEqual(res.agent_statuses["technical"].status, "skipped")
        self.assertEqual(res.agent_statuses["risk"].status, "skipped")

        # F08: Selective run must be distinguished from full report.
        self.assertEqual(res.report_completeness, "complete_selective")
        self.assertTrue(
            any("Selective research run" in lim for lim in res.data_limitations)
        )

    def test_auth_and_db_persistence_and_ownership_integration(self):
        # Set up isolated in-memory SQLite database.
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(bind=engine)
        SessionTesting = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=engine,
        )
        db = SessionTesting()

        try:
            user_a = create_user(
                db,
                email="user_a@example.com",
                password_hash="hashed_a",
            )
            user_b = create_user(
                db,
                email="user_b@example.com",
                password_hash="hashed_b",
            )

            # 1. Missing, invalid, and expired JWT rejected.
            with self.assertRaises(HTTPException) as ctx_missing:
                get_current_user(token=None, db=db)
            self.assertEqual(ctx_missing.exception.status_code, 401)

            with self.assertRaises(HTTPException) as ctx_bad:
                get_current_user(token="invalid.jwt.token", db=db)
            self.assertEqual(ctx_bad.exception.status_code, 401)

            expired_token = create_access_token(
                str(user_a.user_id),
                expires_delta=dt.timedelta(minutes=-5),
            )
            with self.assertRaises(HTTPException) as ctx_exp:
                get_current_user(token=expired_token, db=db)
            self.assertEqual(ctx_exp.exception.status_code, 401)

            valid_token = create_access_token(str(user_a.user_id))
            authed_user = get_current_user(token=valid_token, db=db)
            self.assertEqual(str(authed_user.user_id), str(user_a.user_id))

            # 2. Automatic ResearchTask creation, agent persistence, source dedup.
            res = self.service.orchestrate(
                SupervisorResearchRequest(
                    ticker="INFY",
                    market="NSE",
                    period="6mo",
                ),
                db=db,
                user_id=user_a.user_id,
                agent_runners=_build_mock_runners("Infosys Limited"),
            )
            self.assertIsNotNone(res.task_id)

            task_row = get_research_task(
                db,
                res.task_id
                if not isinstance(res.task_id, str)
                else uuid.UUID(res.task_id),
            )
            self.assertIsNotNone(task_row)
            self.assertEqual(task_row.status.value, "COMPLETED")
            self.assertEqual(task_row.market, "NSE")

            agent_rows = get_all_agent_results_for_task(db, task_row.task_id)
            self.assertEqual(len(agent_rows), 4)

            # Retry source insert must not duplicate SourceDocument rows.
            inserted_again = bulk_save_source_documents(
                db,
                task_row.task_id,
                [
                    {
                        "source_type": "NEWS_ARTICLE",
                        "source_url": "https://www.reuters.com/technology/sample-story",
                        "title": "Infosys announces quarterly update",
                    }
                ],
            )
            self.assertEqual(inserted_again, 0)

            source_doc = (
                db.query(SourceDocument)
                .filter(SourceDocument.task_id == task_row.task_id)
                .first()
            )
            self.assertIsNotNone(source_doc)

            # R01: Article date is retained instead of using the current timestamp.
            self.assertEqual(source_doc.published_at.date(), dt.date(2026, 12, 10))

            # R09: Reusing task_id with mismatched ticker/market/period raises conflict.
            with self.assertRaises(TaskConflictError):
                ensure_task_for_user(
                    db,
                    user_a.user_id,
                    ticker_symbol="AAPL",
                    market="US",
                    requested_period="6mo",
                    task_id=str(task_row.task_id),
                )

            # R03: Standalone POST /analysis/news checks task ownership.
            from backend.app.routers.analysis import analyze_news
            from backend.app.schemas.news import NewsAnalysisRequest

            with self.assertRaises(HTTPException) as ctx_news_owner:
                analyze_news(
                    NewsAnalysisRequest(
                        ticker="INFY",
                        task_id=str(task_row.task_id),
                        articles=[],
                    ),
                    current_user=user_b,
                    db=db,
                )
            self.assertEqual(ctx_news_owner.exception.status_code, 403)

            # R10: Persistence errors are not silently swallowed.
            with patch(
                "backend.app.services.supervisor_persistence.upsert_agent_result",
                side_effect=RuntimeError("DB down"),
            ):
                with self.assertRaises(PersistenceError):
                    record_agent_state(
                        db,
                        str(task_row.task_id),
                        "news",
                        "completed",
                        attempts=1,
                    )

            # R12: Async endpoint returns PENDING task_id immediately for polling.
            from fastapi import BackgroundTasks

            bg = BackgroundTasks()
            async_resp = start_supervised_research_async(
                SupervisorResearchRequest(
                    ticker="INFY",
                    market="NSE",
                    period="6mo",
                ),
                background_tasks=bg,
                current_user=user_a,
                db=db,
            )
            self.assertEqual(async_resp.status, "PENDING")
            self.assertTrue(async_resp.status_url.endswith(async_resp.task_id))

            # F05: Reject concurrent duplicate execution of PENDING/RUNNING task.
            with self.assertRaises(TaskConflictError):
                ensure_task_for_user(
                    db,
                    user_a.user_id,
                    ticker_symbol="INFY",
                    market="NSE",
                    requested_period="6mo",
                    task_id=async_resp.task_id,
                    allow_pending_handoff=False,
                )

            # F06: Background orchestration exception finalizes task as FAILED.
            from backend.app.routers.supervisor import _run_background_orchestration

            with (
                patch(
                    "backend.app.routers.supervisor.SessionLocal",
                    return_value=SessionTesting(),
                ),
                patch.object(
                    supervisor_agent,
                    "orchestrate",
                    side_effect=RuntimeError("Worker crash"),
                ),
            ):
                _run_background_orchestration(
                    SupervisorResearchRequest(
                        ticker="INFY",
                        market="NSE",
                        period="6mo",
                    ).model_dump(),
                    user_a.user_id,
                    async_resp.task_id,
                )

            failed_task = get_research_task(
                db,
                uuid.UUID(async_resp.task_id),
            )
            self.assertEqual(failed_task.status.value, "FAILED")

            # F04: Stale context warning propagates into Supervisor response.
            stale_ctx = SharedMarketContext(
                requested_ticker="INFY",
                bare_ticker="INFY",
                yf_symbol="INFY.NS",
                market="NSE",
                period="6mo",
                company_name="Infosys Limited",
                is_stale_data=True,
                staleness_warning=(
                    "Cached historical prices for INFY.NS are stale; "
                    "live market refresh failed."
                ),
            )
            stale_res = self.service.orchestrate(
                SupervisorResearchRequest(ticker="INFY"),
                agent_runners=_build_mock_runners("Infosys Limited"),
                shared_context_override=stale_ctx,
            )
            self.assertTrue(any("stale" in w.lower() for w in stale_res.warnings))
            self.assertTrue(
                any("stale" in limitation.lower() for limitation in stale_res.data_limitations)
            )

            # R07: Exchange suffix mismatch rejected.
            bad_exch = validate_agent_output(
                "fundamental",
                {"ticker": "INFY.BO", "revenue": 1000.0},
                expected_ticker="INFY.NS",
            )
            self.assertFalse(bad_exch.is_valid)

            # 3. Polling endpoint works for the owning user and blocks other users.
            status_resp = get_supervised_task_status(
                task_id=str(task_row.task_id),
                current_user=user_a,
                db=db,
            )
            self.assertEqual(status_resp.status, "COMPLETED")
            self.assertEqual(len(status_resp.agents), 4)

            with self.assertRaises(HTTPException) as ctx_forbidden:
                get_supervised_task_status(
                    task_id=str(task_row.task_id),
                    current_user=user_b,
                    db=db,
                )
            self.assertEqual(ctx_forbidden.exception.status_code, 403)

            # MODULE 9: Authenticated research task history.
            history_user_a = get_supervised_task_history(
                current_user=user_a,
                db=db,
            )

            self.assertTrue(
                any(str(item.task_id) == str(task_row.task_id) for item in history_user_a)
            )

            history_task = next(
                item
                for item in history_user_a
                if str(item.task_id) == str(task_row.task_id)
            )
            self.assertEqual(history_task.ticker_symbol, "INFY")
            self.assertEqual(history_task.market, "NSE")
            self.assertEqual(history_task.status, "COMPLETED")

            # User B must not see User A's research task.
            history_user_b = get_supervised_task_history(
                current_user=user_b,
                db=db,
            )
            self.assertFalse(
                any(str(item.task_id) == str(task_row.task_id) for item in history_user_b)
            )

            # User B has no tasks, so their history should be empty.
            self.assertEqual(history_user_b, [])

        finally:
            db.close()

    def test_supervisor_fastapi_routes_registered_and_sanitized(self):
        route_paths = {route.path for route in app.routes}

        self.assertIn("/supervisor/graph", route_paths)
        self.assertIn("/supervisor/research", route_paths)
        self.assertIn("/supervisor/research/{ticker}", route_paths)
        self.assertIn("/supervisor/status/{task_id}", route_paths)

        # MODULE 9: Research task history route.
        self.assertIn("/supervisor/tasks", route_paths)

        graph_data = get_supervisor_graph()
        self.assertIn("supervisor_plan", graph_data["nodes"])

        dummy_user = SimpleNamespace(
            user_id="00000000-0000-0000-0000-000000000001"
        )
        mock_res = self.service.orchestrate(
            SupervisorResearchRequest(
                ticker="INFY",
                company_name="Infosys Limited",
            ),
            agent_runners=_build_mock_runners("Infosys Limited"),
        )

        with patch.object(supervisor_agent, "orchestrate", return_value=mock_res):
            post_res = run_supervised_research(
                SupervisorResearchRequest(
                    ticker="INFY",
                    company_name="Infosys Limited",
                ),
                current_user=dummy_user,
                db=None,
            )
            self.assertEqual(post_res.workflow_status, "completed")

            get_res = run_supervised_research_by_ticker(
                ticker="INFY",
                company_name="Infosys Limited",
                market="AUTO",
                period="6mo",
                max_retries=1,
                current_user=dummy_user,
                db=None,
            )
            self.assertTrue(get_res.ready_for_report)

        # R04: Supervisor Fundamental uses shared multi-period and peer pipeline.
        ctx = SharedMarketContext(
            requested_ticker="INFY",
            bare_ticker="INFY",
            yf_symbol="INFY.NS",
            market="NSE",
            period="6mo",
            company_name="Infosys Limited",
            sector="IT",
            currency="INR",
            data_source="test",
            income_periods=[
                ("2026-03-31", {"Total Revenue": 1200.0, "Net Income": 240.0}),
                ("2025-03-31", {"Total Revenue": 1000.0, "Net Income": 200.0}),
            ],
            balance_periods=[
                (
                    "2026-03-31",
                    {
                        "Total Assets": 3000.0,
                        "Total Debt": 300.0,
                        "Stockholders Equity": 1500.0,
                    },
                ),
            ],
        )
        sup_fund_res = self.service.orchestrate(
            SupervisorResearchRequest(ticker="INFY", agents=["fundamental"]),
            shared_context_override=ctx,
        )
        self.assertEqual(sup_fund_res.fundamental["revenue_growth_pct"], 20.0)
        self.assertEqual(sup_fund_res.fundamental["earnings_growth_pct"], 20.0)

        with patch.object(
            supervisor_agent,
            "orchestrate",
            side_effect=RuntimeError("SECRET_DB_DSN"),
        ):
            with self.assertRaises(HTTPException) as ctx_500:
                run_supervised_research(
                    SupervisorResearchRequest(ticker="INFY"),
                    current_user=dummy_user,
                    db=None,
                )
            self.assertEqual(ctx_500.exception.status_code, 500)
            self.assertNotIn("SECRET_DB_DSN", ctx_500.exception.detail)


if __name__ == "__main__":
    unittest.main()
