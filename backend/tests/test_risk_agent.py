import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.main import app
from backend.app.routers.analysis import analyze_risk, analyze_risk_db
from backend.app.schemas.risk import RiskAnalysisRequest
from backend.app.services.fundamental_agent import run_fundamental_from_db
from backend.app.services.risk_agent import (
    calculate_historical_volatility,
    calculate_maximum_drawdown,
    risk_agent,
)


class TestRiskAndFundamentalAgents(unittest.TestCase):
    def test_maximum_drawdown_math(self):
        # Peak 120 -> trough 90 => 30 / 120 = 0.25 (25%)
        prices = [100.0, 120.0, 108.0, 90.0, 110.0]
        self.assertEqual(calculate_maximum_drawdown(prices), 0.25)
        self.assertIsNone(calculate_maximum_drawdown([100.0]))

    def test_historical_volatility_math(self):
        self.assertEqual(calculate_historical_volatility([100.0, 100.0, 100.0]), 0.0)
        vol = calculate_historical_volatility([100.0, 102.0, 99.0, 103.0, 101.0])
        self.assertIsNotNone(vol)
        self.assertGreater(vol, 0.0)
        self.assertIsNone(calculate_historical_volatility([100.0]))

    def test_risk_agent_levels_and_conflicts(self):
        low_req = RiskAnalysisRequest(
            ticker="INFY",
            historical_volatility=12.0,
            maximum_drawdown=0.05,
        )
        low_res = risk_agent.analyze(low_req)
        self.assertEqual(low_res.risk_level, "low")

        conflict_req = RiskAnalysisRequest(
            ticker="INFY",
            historical_volatility=36.0,
            maximum_drawdown=0.28,
            financial_risks=["High debt-to-assets ratio."],
            sector_risks=["FX volatility."],
            agent_conflicts=["Technical bullish vs Fundamental WEAK."],
        )
        conflict_res = risk_agent.analyze(conflict_req)
        self.assertEqual(conflict_res.risk_level, "high")
        self.assertEqual(len(conflict_res.agent_conflicts), 1)
        self.assertTrue(any("Conflicting findings" in w for w in conflict_res.warnings))

        empty_res = risk_agent.analyze(RiskAnalysisRequest(ticker="NONE"))
        self.assertEqual(empty_res.risk_level, "undetermined")
        self.assertGreater(len(empty_res.warnings), 0)

    def test_fundamental_from_db_handles_empty_db_cleanly(self):
        res = run_fundamental_from_db(db=None, ticker="TESTEMPTY", auto_fetch=False)
        self.assertEqual(res.ticker, "TESTEMPTY")
        self.assertEqual(res.signal, "INSUFFICIENT_DATA")
        self.assertGreater(len(res.data_limitations), 0)

    def test_risk_router_endpoints(self):
        route_paths = set(app.openapi()["paths"].keys())
        self.assertIn("/analysis/risk", route_paths)
        self.assertIn("/analysis/risk/{ticker}", route_paths)
        self.assertIn("/analysis/fundamental/{ticker}", route_paths)

        dummy_user = SimpleNamespace(user_id="00000000-0000-0000-0000-000000000001")
        post_res = analyze_risk(
            RiskAnalysisRequest(
                ticker="INFY",
                historical_volatility=18.5,
                maximum_drawdown=0.12,
            ),
            current_user=dummy_user,
        )
        self.assertEqual(post_res.ticker, "INFY")
        self.assertEqual(post_res.risk_level, "moderate")

        with patch("backend.app.routers.analysis.run_risk_from_db", return_value=post_res):
            get_res = analyze_risk_db(ticker="INFY", period="1y", current_user=dummy_user, db=None)
            self.assertEqual(get_res.ticker, "INFY")
            self.assertEqual(get_res.risk_level, "moderate")


if __name__ == "__main__":
    unittest.main()



