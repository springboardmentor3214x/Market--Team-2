import datetime as dt
import unittest

import pandas as pd
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.agents.technical_analysis.indicators import calculate_indicators
from backend.app.db.session import Base
from backend.app.models.market_data import StockMetadata
from backend.app.schemas.fundamental import FundamentalAnalysisRequest
from backend.app.schemas.news import NewsAnalysisRequest, NewsArticle
from backend.app.schemas.risk import RiskAnalysisRequest
from backend.app.schemas.technical import TechnicalAnalysisRequest
from backend.app.schemas.user import UserRegister
from backend.app.services.fundamental_agent import fundamental_agent, run_fundamental_from_db
from backend.app.services.market_data import MarketDataService
from backend.app.services.news_agent import news_agent
from backend.app.services.risk_agent import risk_agent
from backend.app.services.technical_agent import technical_agent
from models import Company, FinancialStatement


class TestPhaseBFixes(unittest.TestCase):
    def test_password_strength_validation(self):
        with self.assertRaises(ValidationError):
            UserRegister(email="test@example.com", password="short")
        with self.assertRaises(ValidationError):
            UserRegister(email="test@example.com", password="onlyletters")
        ok = UserRegister(email="test@example.com", password="StrongPass1")
        self.assertEqual(ok.email, "test@example.com")

    def test_ohlcv_validation_drops_non_positive_and_dedups(self):
        svc = MarketDataService(api_key="")
        df = pd.DataFrame(
            [
                {"date": "2026-12-01", "open": 100, "high": 105, "low": 98, "close": 102, "volume": 1000},
                {"date": "2026-12-01", "open": 100, "high": 105, "low": 98, "close": 102, "volume": 1000},
                {"date": "2026-12-02", "open": -10, "high": 105, "low": 98, "close": 102, "volume": 1000},
                {"date": "2026-12-03", "open": 102, "high": 101, "low": 104, "close": 103, "volume": 500},
            ]
        )
        res = svc.validate_and_organize_data(df)
        clean_df = res["clean_df"]
        self.assertEqual(len(clean_df), 2)
        self.assertEqual(res["report"]["duplicates_removed"], 1)
        self.assertGreaterEqual(res["report"]["anomalies_detected"], 1)

    def test_fundamental_negative_equity_and_multi_period_peers(self):
        neg_res = fundamental_agent.analyze(
            FundamentalAnalysisRequest(
                ticker="INFY",
                revenue=1000.0,
                net_income=100.0,
                total_assets=2000.0,
                total_debt=2500.0,
                shareholders_equity=-500.0,
            )
        )
        self.assertIsNone(neg_res.roe)
        self.assertIsNone(neg_res.debt_to_equity)
        self.assertTrue(any("negative" in w.lower() for w in neg_res.warnings))
        self.assertIsNotNone(neg_res.threshold_basis)

        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine)
        SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        db = SessionTesting()
        try:
            db.add(StockMetadata(ticker="INFY.NS", name="Infosys", sector="IT", pe_ratio=24.0, market_cap=5e12))
            db.add(StockMetadata(ticker="TCS.NS", name="TCS", sector="IT", pe_ratio=28.0, market_cap=8e12))
            db.add(Company(ticker_symbol="INFY.NS", company_name="Infosys", exchange="NSE", currency="INR", data_source="test"))
            db.add(
                FinancialStatement(
                    ticker_symbol="INFY.NS",
                    statement_type="INCOME_STATEMENT",
                    period_ending=dt.date(2026, 3, 31),
                    currency="INR",
                    statement_data={"Total Revenue": 1200.0, "Net Income": 240.0},
                    data_source="test",
                )
            )
            db.add(
                FinancialStatement(
                    ticker_symbol="INFY.NS",
                    statement_type="INCOME_STATEMENT",
                    period_ending=dt.date(2025, 3, 31),
                    currency="INR",
                    statement_data={"Total Revenue": 1000.0, "Net Income": 200.0},
                    data_source="test",
                )
            )
            db.add(
                FinancialStatement(
                    ticker_symbol="INFY.NS",
                    statement_type="BALANCE_SHEET",
                    period_ending=dt.date(2026, 3, 31),
                    currency="INR",
                    statement_data={"Total Assets": 3000.0, "Total Debt": 300.0, "Stockholders Equity": 1500.0},
                    data_source="test",
                )
            )
            db.commit()

            res = run_fundamental_from_db(db, "INFY", auto_fetch=False)
            self.assertEqual(res.revenue_growth_pct, 20.0)
            self.assertEqual(res.earnings_growth_pct, 20.0)
            self.assertIn("TCS.NS", res.peer_comparison)
            self.assertEqual(res.currency, "INR")

            # Ensure Operating Revenue (used by yfinance for companies like TCS.NS) resolves cleanly
            from backend.app.services.fundamental_agent import run_fundamental_from_periods
            op_rev_res = run_fundamental_from_periods(
                db=db,
                ticker="TCS",
                company_name="Tata Consultancy Services Limited",
                sector="IT",
                currency="INR",
                data_source="Yahoo Finance",
                pe_ratio=18.0,
                pb_ratio=7.5,
                market_cap=8e12,
                income_periods=[
                    ("2026-03-31", {"Operating Revenue": 260000.0, "Net Income": 52000.0}),
                    ("2025-03-31", {"Operating Revenue": 250000.0, "Net Income": 50000.0}),
                ],
                balance_periods=[
                    ("2026-03-31", {"Total Assets": 180000.0, "Total Debt": 11000.0, "Stockholders Equity": 108000.0}),
                ],
            )
            self.assertEqual(op_rev_res.revenue, 260000.0)
            self.assertEqual(op_rev_res.net_margin_pct, 20.0)
            self.assertEqual(op_rev_res.revenue_growth_pct, 4.0)
            self.assertIsNotNone(op_rev_res.asset_turnover)
        finally:
            db.close()

    def test_technical_agent_matches_canonical_indicator_engine(self):
        start = dt.date(2026, 1, 1)
        rows = [
            {
                "date": (start + dt.timedelta(days=i)).isoformat(),
                "open": 100.0 + i,
                "high": 102.0 + i,
                "low": 99.0 + i,
                "close": 101.0 + i,
                "volume": 10000,
            }
            for i in range(55)
        ]
        canonical = calculate_indicators(rows)[-1]
        agent_res = technical_agent.analyze(
            TechnicalAnalysisRequest(ticker="INFY", period="6mo"),
            rows,
        )
        self.assertEqual(agent_res.sma, round(float(canonical["SMA_20"]), 4))
        self.assertEqual(agent_res.rsi, round(float(canonical["RSI_14"]), 4))
        self.assertEqual(agent_res.macd, round(float(canonical["MACD"]), 4))
        self.assertEqual(agent_res.macd_histogram, round(float(canonical["MACD_Histogram"]), 4))
        self.assertEqual(len(agent_res.series), 55)

        short_res = technical_agent.analyze(
            TechnicalAnalysisRequest(ticker="INFY", period="1mo"),
            rows[:10],
        )
        self.assertEqual(short_res.signal, "insufficient_data")

    def test_news_recency_near_dups_no_placeholder_url(self):
        req = NewsAnalysisRequest(
            ticker="INFY",
            company_name="Infosys Limited",
            max_age_days=30,
            articles=[
                NewsArticle(
                    headline="Infosys announces Q3 results: profit jumps 15%",
                    source="Reuters",
                    published_at="2026-12-10",
                    url="https://www.reuters.com/infy-q3",
                    description="Infosys beat profit estimates with strong cloud deal momentum.",
                ),
                NewsArticle(
                    headline="Infosys announces Q3 results profit jumps 15 percent",
                    source="Wire Copy",
                    published_at="2026-12-10",
                    url=None,
                ),
                NewsArticle(
                    headline="Infosys Q3 results show margin headwinds and profit decline",
                    source="Bloomberg",
                    published_at="2026-12-11",
                    url="https://www.bloomberg.com/infy-margins",
                    description="Operating costs weighed on Q3 margins despite steady revenue.",
                ),
                NewsArticle(
                    headline="Old Infosys news from last year",
                    source="Archive",
                    published_at="2025-01-01",
                    url="https://example.com/old",
                ),
            ],
        )
        res = news_agent.analyze(req)
        self.assertEqual(res.total_articles, 2)
        self.assertTrue(any("stale article" in w.lower() for w in res.warnings))
        self.assertTrue(any("Contradictory reporting" in c for c in res.conflicting_reports))
        for art in res.articles:
            if art.url:
                self.assertNotIn("finance.yahoo.com/quote", art.url)

    def test_risk_agent_standardizes_pct_and_basis(self):
        res = risk_agent.analyze(
            RiskAnalysisRequest(
                ticker="INFY",
                historical_volatility=22.0,
                maximum_drawdown=0.18,
            ),
            company_name="Infosys Limited",
        )
        self.assertEqual(res.maximum_drawdown, 0.18)
        self.assertEqual(res.maximum_drawdown_pct, 18.0)
        self.assertIsNotNone(res.risk_basis)
        self.assertTrue(any("Infosys Limited" in s for s in res.alternative_scenarios))

    def test_r05_r06_custom_technical_periods_and_log_return_volatility(self):
        start = dt.date(2026, 1, 1)
        rows = [
            {
                "date": (start + dt.timedelta(days=i)).isoformat(),
                "open": 100.0 + i,
                "high": 102.0 + i,
                "low": 99.0 + i,
                "close": 101.0 + i,
                "volume": 10000,
            }
            for i in range(40)
        ]
        custom_res = technical_agent.analyze(
            TechnicalAnalysisRequest(ticker="INFY", period="6mo", sma_period=10, ema_period=9, rsi_period=7),
            rows,
        )
        canonical_custom = calculate_indicators(rows, sma_period=10, ema_period=9, rsi_period=7)[-1]
        self.assertEqual(custom_res.sma, round(float(canonical_custom["SMA_10"]), 4))
        self.assertEqual(custom_res.ema, round(float(canonical_custom["EMA_9"]), 4))
        self.assertEqual(custom_res.rsi, round(float(canonical_custom["RSI_7"]), 4))
        # F07: Custom indicator periods reflected in explanation text
        self.assertIn("SMA(10)", custom_res.explanation)
        self.assertIn("EMA(9)", custom_res.explanation)
        self.assertIn("RSI(7)", custom_res.explanation)

        # R06: RiskAgent volatility with window=20 matches TechnicalAgent 20-day log-return volatility
        from backend.app.services.risk_agent import calculate_historical_volatility
        risk_vol_20 = calculate_historical_volatility([r["close"] for r in rows], window=20)
        self.assertAlmostEqual(risk_vol_20, custom_res.historical_volatility, delta=0.5)

    def test_r11_official_news_domain_verification(self):
        # Untrusted blog with 'Official Announcement' in headline/source must NOT be marked official
        stype_blog, is_off_blog = news_agent.classify_source_type(
            source="Random Press Release Blog",
            url="https://random-blog.example.com/official-announcement",
            headline="Official Announcement: Infosys Press Release",
            bare_ticker="INFY",
        )
        self.assertEqual(stype_blog, "news_report")
        self.assertFalse(is_off_blog)

        # Verified official domain IS marked official
        stype_off, is_off_true = news_agent.classify_source_type(
            source="Infosys Newsroom",
            url="https://www.infosys.com/newsroom/press-releases/2026/deal.html",
            headline="Infosys signs deal",
            bare_ticker="INFY",
        )
        self.assertEqual(stype_off, "official_announcement")
        self.assertTrue(is_off_true)


if __name__ == "__main__":
    unittest.main()
