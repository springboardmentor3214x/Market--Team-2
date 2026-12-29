
import datetime as dt
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import patch

try:
    from backend.app.schemas.news import NewsAnalysisRequest, NewsArticle
except ImportError:
    # Allow running news-agent tests in environments without pydantic[email]
    schemas_pkg = types.ModuleType("backend.app.schemas")
    schemas_pkg.__path__ = ["backend/app/schemas"]
    sys.modules["backend.app.schemas"] = schemas_pkg
    from backend.app.schemas.news import NewsAnalysisRequest, NewsArticle

from backend.app.services.news_agent import NewsAgentService, news_agent

try:
    import sqlalchemy  # noqa: F401
    from backend.main import app
    from backend.app.routers.analysis import analyze_news, get_live_news_analysis
    HAS_SQLALCHEMY = True
except ImportError:
    HAS_SQLALCHEMY = False


class TestNewsAgentModule5(unittest.TestCase):
    def setUp(self):
        self.service = NewsAgentService()

    def test_company_relevance_filter(self):
        _, _, aliases, _, _ = self.service.resolve_company_profile("INFY", "Infosys Limited")
        self.assertTrue(
            self.service.is_relevant_to_company(
                "Infosys announces major cloud partnership in Europe", "INFY", aliases
            )
        )
        self.assertTrue(
            self.service.is_relevant_to_company(
                "INFY shares gain 2% after quarterly earnings", "INFY", aliases
            )
        )
        self.assertFalse(
            self.service.is_relevant_to_company(
                "Global semiconductor supply chain faces tariff pressures", "INFY", aliases
            )
        )

    def test_official_announcement_vs_news_report(self):
        official_type, is_official = self.service.classify_source_type(
            source="BSE India Corporate Filings",
            url="https://www.bseindia.com/xml-data/corpfiling/AttachLive/infy-q3.pdf",
            headline="Infosys Limited Q3 Financial Results Filing",
            bare_ticker="INFY",
        )
        self.assertEqual(official_type, "official_announcement")
        self.assertTrue(is_official)

        report_type, is_report_official = self.service.classify_source_type(
            source="Reuters",
            url="https://www.reuters.com/technology/infosys-results-2026",
            headline="Infosys beats Q3 profit estimates on strong cloud demand",
            bare_ticker="INFY",
        )
        self.assertEqual(report_type, "news_report")
        self.assertFalse(is_report_official)

    def test_contextual_sentiment_classification(self):
        pos_label, pos_score, _ = self.service.classify_sentiment(
            "Infosys surges on record quarterly profit beat and dividend announcement"
        )
        self.assertEqual(pos_label, "positive")
        self.assertGreater(pos_score, 0.15)

        neg_label, neg_score, _ = self.service.classify_sentiment(
            "Company faces regulatory fraud probe, steep revenue decline, and heavy penalty"
        )
        self.assertEqual(neg_label, "negative")
        self.assertLess(neg_score, -0.15)

        neu_label, _, _ = self.service.classify_sentiment(
            "Company schedules annual general meeting for shareholders on Friday"
        )
        self.assertEqual(neu_label, "neutral")

    def test_deduplication_and_corporate_events(self) -> None:
        request = NewsAnalysisRequest(
            ticker="INFY",
            company_name="Infosys Limited",
            max_age_days=365,
            articles=[
                NewsArticle(
                    headline="Infosys signs $500M AI partnership with European bank",
                    source="Infosys Press Release",
                    published_at="2026-11-25",
                    url="https://www.infosys.com/newsroom/press-releases/2026/ai-bank.html",
                    description="Infosys announced a multi-year strategic AI partnership.",
                ),
                NewsArticle(
                    headline="Infosys signs $500M AI partnership with European bank",
                    source="Duplicate Wire",
                    published_at="2026-11-25",
                    url="https://example.com/dup",
                ),
                NewsArticle(
                    headline="Infosys Q3 results: Net profit rises 12% YoY, guidance raised",
                    source="Economic Times",
                    published_at="2026-11-24",
                    url="https://economictimes.indiatimes.com/infy-q3",
                ),
            ],
        )

        result = self.service.analyze(request)
        self.assertEqual(result.total_articles, 2)
        self.assertEqual(result.official_announcements_count, 1)
        self.assertEqual(result.news_reports_count, 1)
        self.assertGreaterEqual(len(result.corporate_events), 2)
        self.assertTrue(any("Removed 1 duplicate" in w for w in result.warnings))
        categories = {ev.event_type for ev in result.corporate_events}
        self.assertIn("Partnerships & Contracts", categories)
        self.assertIn("Quarterly Financial Results", categories)

    def test_conflicting_reports_and_uncertainty(self):
        recent = (dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=2)).isoformat()
        request = NewsAnalysisRequest(
            ticker="INFY",
            company_name="Infosys Limited",
            articles=[
                NewsArticle(
                    headline="Infosys wins major cloud transformation deal, stock rallies",
                    source="Mint",
                    published_at=recent,
                    url="https://livemint.com/infy-deal",
                ),
                NewsArticle(
                    headline="Infosys faces margin slump and client lawsuit over contract delay",
                    source="Bloomberg",
                    published_at=recent,
                    url="https://bloomberg.com/infy-lawsuit",
                ),
                NewsArticle(
                    headline="Rumors suggest Infosys may consider acquisition of EU consultancy",
                    source="Market Blog",
                    published_at=recent,
                    url="https://example.com/rumor",
                ),
            ],
        )

        result = self.service.analyze(request)
        self.assertEqual(result.overall_sentiment, "mixed")
        self.assertGreaterEqual(len(result.conflict_details), 2)
        conflict_types = {c.conflict_type for c in result.conflict_details}
        self.assertIn("divergent_sentiment", conflict_types)
        self.assertIn("unconfirmed_report", conflict_types)
        # Ensure original source URLs are retained
        all_urls = [s.url for c in result.conflict_details for s in c.sources]
        self.assertIn("https://livemint.com/infy-deal", all_urls)
        self.assertIn("https://bloomberg.com/infy-lawsuit", all_urls)

    def test_unavailable_news_handling(self):
        request = NewsAnalysisRequest(
            ticker="UNKNOWNCO",
            company_name="Unknown Co",
            articles=[],
            auto_fetch=False,
        )
        result = self.service.analyze(request)
        self.assertEqual(result.overall_sentiment, "insufficient_data")
        self.assertEqual(result.total_articles, 0)
        self.assertGreater(len(result.warnings), 0)
        self.assertGreater(len(result.data_limitations), 0)

    @unittest.skipUnless(HAS_SQLALCHEMY, "sqlalchemy not installed in current Python environment")
    def test_api_endpoints_post_and_get(self):
        route_paths = set(app.openapi()["paths"].keys())
        self.assertIn("/analysis/news", route_paths)
        self.assertIn("/analysis/news/{ticker}", route_paths)

        recent = (dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=2)).isoformat()
        post_req = NewsAnalysisRequest(
            ticker="INFY",
            company_name="Infosys Limited",
            articles=[
                NewsArticle(
                    headline="Infosys expands generative AI platform with global partner",
                    source="Business Standard",
                    published_at=recent,
                    url="https://business-standard.com/infy-ai",
                )
            ],
        )
        dummy_user = SimpleNamespace(user_id="00000000-0000-0000-0000-000000000001")
        post_data = analyze_news(post_req, current_user=dummy_user, db=None)
        self.assertEqual(post_data.ticker, "INFY")
        self.assertEqual(post_data.total_articles, 1)
        self.assertIn("investment recommendations", post_data.disclaimer)

        mock_articles = [
            NewsArticle(
                headline="Infosys reports strong Q3 earnings and raises guidance",
                source="Reuters",
                published_at=recent,
                url="https://reuters.com/infy-q3",
            )
        ]
        with patch.object(news_agent, "fetch_live_news", return_value=mock_articles):
            get_data = get_live_news_analysis(
                ticker="INFY",
                company_name="Infosys",
                max_articles=12,
                current_user=dummy_user,
                db=None,
            )
            self.assertEqual(get_data.ticker, "INFY")
            self.assertEqual(get_data.total_articles, 1)
            self.assertEqual(get_data.overall_sentiment, "positive")


if __name__ == "__main__":
    unittest.main()



