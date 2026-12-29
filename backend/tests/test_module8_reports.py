import datetime as dt
import json
import unittest
import uuid
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.security import create_access_token
from backend.app.crud.crud_module3 import (
    create_research_task,
    get_report_by_task,
    get_research_task,
    save_research_report,
    update_task_status,
)
from backend.app.crud.crud_user import create_user
from backend.app.db.session import Base, get_db
from backend.app.models.research_models import TaskStatus
from backend.app.schemas.news import NewsArticle
from backend.app.schemas.supervisor import SupervisorResearchRequest
from backend.app.services.news_agent import news_agent
from backend.app.services.report_exporter import (
    build_download_filename,
    export_report_to_markdown,
    export_report_to_pdf,
    render_technical_chart_buffers,
)
from backend.app.services.report_generator import (
    _try_llm_polish_narratives,
    build_report_document,
    build_report_from_task,
)
from backend.app.services.supervisor_agent import SupervisorAgentService
from backend.main import app
from backend.tests.test_supervisor_integration import (
    _make_shared_context,
    _sample_articles,
)


class TestModule8ResearchReports(unittest.TestCase):
    """Comprehensive verification for Module 8 — Report Generation, Exporters, DB Persistence & API."""

    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = self.SessionLocal()
        self.user_a = create_user(self.db, email="alice@example.com", password_hash="hashed_a")
        self.user_b = create_user(self.db, email="bob@example.com", password_hash="hashed_b")
        self.supervisor = SupervisorAgentService()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _run_infosys_supervisor(self, *, weak_fundamentals=False, sentiment="positive", agents=None):
        ctx = _make_shared_context(
            "INFY",
            "Infosys Limited",
            trend="up",
            weak_fundamentals=weak_fundamentals,
        )
        ctx.description = "Infosys Limited provides digital services, consulting & cloud solutions."
        ctx.website = "https://www.infosys.com"
        req = SupervisorResearchRequest(
            ticker="INFY",
            company_name="Infosys Limited",
            market="NSE",
            period="6mo",
            agents=agents or ["fundamental", "technical", "news", "risk"],
        )
        with patch.object(news_agent, "fetch_live_news", return_value=_sample_articles(sentiment)):
            return self.supervisor.orchestrate(
                req,
                db=self.db,
                user_id=self.user_a.user_id,
                shared_context_override=ctx,
            )

    def test_full_four_agent_report_sections_and_persistence(self):
        sup_res = self._run_infosys_supervisor()
        self.assertEqual(sup_res.workflow_status, "completed")
        self.assertIsNotNone(sup_res.task_id)

        task_uuid = uuid.UUID(sup_res.task_id)
        report_row = get_report_by_task(self.db, task_uuid)
        self.assertIsNotNone(report_row)
        self.assertIn("module8_report", report_row.report_content)

        m8 = report_row.report_content["module8_report"]
        # Section A
        self.assertEqual(m8["company_overview"]["company_name"], "Infosys Limited")
        self.assertEqual(m8["company_overview"]["ticker"], "INFY")
        self.assertEqual(m8["company_overview"]["market"], "NSE")
        self.assertEqual(m8["company_overview"]["sector"], "Information Technology")
        self.assertIn("digital services", m8["company_overview"]["description"])
        # Section B
        self.assertTrue(m8["fundamental_analysis"]["available"])
        self.assertIsNotNone(m8["fundamental_analysis"]["revenue"])
        self.assertIsNotNone(m8["fundamental_analysis"]["pe_ratio"])
        self.assertIsNotNone(m8["fundamental_analysis"]["roe"])
        self.assertIsNotNone(m8["fundamental_analysis"]["revenue_growth_pct"])
        # Section C
        self.assertTrue(m8["technical_analysis"]["available"])
        self.assertIsNotNone(m8["technical_analysis"]["sma"])
        self.assertIsNotNone(m8["technical_analysis"]["ema"])
        self.assertIsNotNone(m8["technical_analysis"]["rsi"])
        self.assertIsNotNone(m8["technical_analysis"]["macd"])
        self.assertGreater(len(m8["technical_analysis"]["series"]), 20)
        ts = m8["technical_analysis"]["trend_summary"]
        self.assertIsNotNone(ts["period_change_pct"])
        self.assertGreater(ts["period_high"], ts["period_low"])
        # Section D
        self.assertTrue(m8["news_and_sentiment"]["available"])
        self.assertEqual(m8["news_and_sentiment"]["total_articles"], 2)
        self.assertTrue(all(a["url"].startswith("https://") for a in m8["news_and_sentiment"]["articles"]))
        # Section E
        self.assertTrue(m8["risk_assessment"]["available"])
        self.assertIsNotNone(m8["risk_assessment"]["historical_volatility"])
        self.assertIsNotNone(m8["risk_assessment"]["maximum_drawdown_pct"])
        # Section F & G
        self.assertIn("fundamental", m8["conflicting_findings"]["signal_matrix"])
        self.assertGreaterEqual(len(m8["sources_and_limitations"]["sources"]), 3)
        self.assertTrue(m8["sources_and_limitations"]["report_generated_at"])

    def test_conflicting_findings_and_special_characters_in_exports(self):
        sup_res = self._run_infosys_supervisor(weak_fundamentals=True, sentiment="negative")
        task_uuid = uuid.UUID(sup_res.task_id)
        task_row = get_research_task(self.db, task_uuid)
        doc = build_report_from_task(self.db, task_row)

        self.assertTrue(doc.conflicting_findings.has_conflicts)
        self.assertGreater(doc.conflicting_findings.total_conflicts, 0)
        self.assertGreater(len(doc.conflicting_findings.cross_agent_conflicts), 0)

        # Inject XML-sensitive characters & unsafe URL to test escaping and URL sanitization
        doc.company_overview.company_name = 'Infosys & R&D <Global> "Limited"'
        doc.news_and_sentiment.articles[0].headline = "Infosys wins Q4 deal & lifts <cloud> margin | FY26"
        doc.news_and_sentiment.articles[0].url = "javascript:alert(1)"

        # Charts render in-memory cleanly
        charts = render_technical_chart_buffers(doc.technical_analysis, doc.company_overview.ticker, "INR")
        self.assertIn("price_ma", charts)
        self.assertIn("rsi", charts)
        self.assertIn("macd", charts)
        self.assertIn("volume", charts)
        for buf in charts.values():
            self.assertTrue(buf.getvalue().startswith(b"\x89PNG"))

        # PDF export succeeds with valid PDF header and substantial size
        pdf_bytes = export_report_to_pdf(doc)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_bytes), 20_000)

        # Markdown export includes all sections A–G, escapes pipe, strips javascript: link
        md = export_report_to_markdown(doc)
        for heading in (
            "## A. Company Overview",
            "## B. Fundamental Analysis",
            "## C. Technical Analysis",
            "## D. News and Sentiment Summary",
            "## E. Risk Assessment",
            "## F. Conflicting Findings",
            "## G. Sources, Timestamps, and Limitations",
        ):
            self.assertIn(heading, md)
        self.assertIn("\\| FY26", md)
        self.assertNotIn("javascript:alert(1)", md)
        self.assertIn("cannot guarantee future stock price movements", md)

        # Safe filename sanitizer
        fname = build_download_filename(doc, "pdf")
        self.assertTrue(fname.endswith(".pdf"))
        self.assertNotIn("/", fname)
        self.assertNotIn("..", fname)

    def test_selective_and_missing_sections_never_fabricated(self):
        sup_res = self._run_infosys_supervisor(agents=["fundamental"])
        self.assertEqual(sup_res.report_completeness, "complete_selective")
        report_row = get_report_by_task(self.db, uuid.UUID(sup_res.task_id))
        m8 = report_row.report_content["module8_report"]

        self.assertTrue(m8["fundamental_analysis"]["available"])
        self.assertFalse(m8["technical_analysis"]["available"])
        self.assertEqual(m8["technical_analysis"]["status"], "skipped")
        self.assertIsNone(m8["technical_analysis"]["sma"])
        self.assertFalse(m8["news_and_sentiment"]["available"])
        self.assertEqual(m8["news_and_sentiment"]["total_articles"], 0)
        self.assertFalse(m8["risk_assessment"]["available"])
        self.assertGreaterEqual(len(m8["sources_and_limitations"]["missing_sections"]), 3)

        # Exporting partial report without chart series must still produce valid PDF & MD
        from backend.app.schemas.report import ResearchReportDocument
        doc = ResearchReportDocument.model_validate(m8)
        pdf_bytes = export_report_to_pdf(doc)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        md = export_report_to_markdown(doc)
        self.assertIn("skipped", md.lower())

    def test_optional_llm_narrative_grounding_guardrail(self):
        sup_res = self._run_infosys_supervisor()
        report_row = get_report_by_task(self.db, uuid.UUID(sup_res.task_id))
        from backend.app.schemas.report import ResearchReportDocument
        doc = ResearchReportDocument.model_validate(report_row.report_content["module8_report"])

        # 1. Ungrounded hallucinated figure (999.77) must be REJECTED and fall back cleanly
        bad_resp = MagicMock()
        bad_resp.json.return_value = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "executive_summary": "Infosys target price is 999.77 based on growth.",
                        "fundamental_narrative": "Solid revenue.",
                        "technical_narrative": "Upward trend.",
                        "news_narrative": "Positive news.",
                        "risk_narrative": "Moderate risk.",
                        "conflict_narrative": "No conflicts.",
                    })
                }
            }]
        }
        bad_resp.raise_for_status.return_value = None
        with patch("backend.app.services.report_generator.settings.OPENAI_API_KEY", "test-key"), \
             patch("backend.app.services.report_generator.settings.GEMINI_API_KEY", ""), \
             patch("backend.app.services.report_generator.settings.REPORT_LLM_PROVIDER", "openai"), \
             patch("backend.app.services.report_generator.httpx.post", return_value=bad_resp):
            polished, engine = _try_llm_polish_narratives(doc)
        self.assertIsNone(polished)
        self.assertEqual(engine, "deterministic")

        # 2. Grounded response using only validated numbers is accepted
        rev = doc.fundamental_analysis.revenue
        good_resp = MagicMock()
        good_resp.json.return_value = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "executive_summary": f"Infosys Limited ({doc.company_overview.ticker}) shows strong metrics with revenue of {rev}.",
                        "fundamental_narrative": f"Net margin stands at {doc.fundamental_analysis.net_margin_pct}%.",
                        "technical_narrative": f"RSI(14) is {doc.technical_analysis.rsi}.",
                        "news_narrative": "Two positive news items were retrieved.",
                        "risk_narrative": "Historical volatility and drawdown remain measured.",
                        "conflict_narrative": "No material cross-agent conflicts were detected.",
                    })
                }
            }]
        }
        good_resp.raise_for_status.return_value = None
        with patch("backend.app.services.report_generator.settings.OPENAI_API_KEY", "test-key"), \
             patch("backend.app.services.report_generator.settings.GEMINI_API_KEY", ""), \
             patch("backend.app.services.report_generator.settings.REPORT_LLM_PROVIDER", "openai"), \
             patch("backend.app.services.report_generator.httpx.post", return_value=good_resp):
            polished_ok, engine_ok = _try_llm_polish_narratives(doc)
        self.assertIsNotNone(polished_ok)
        self.assertTrue(engine_ok.startswith("openai:"))

    def test_legacy_module7_report_hydrates_and_exports(self):
        """Ensures older ResearchReport rows without 'module8_report' still load and export cleanly."""
        task = create_research_task(self.db, self.user_a.user_id, "INFY", "NSE", "6mo")
        update_task_status(self.db, task.task_id, TaskStatus.COMPLETED)
        legacy_payload = {
            "ticker": "INFY",
            "company_name": "Infosys Limited",
            "market": "NSE",
            "period": "6mo",
            "workflow_status": "completed",
            "agents": {
                "fundamental": {"ticker": "INFY", "signal": "STRONG", "revenue": 180000.0, "roe": 21.5},
                "technical": None,
                "news": None,
                "risk": None,
            },
            "conflicting_findings": [],
            "warnings": [],
            "data_limitations": ["Legacy run without technical/news/risk."],
        }
        save_research_report(
            self.db,
            task.task_id,
            report_content=legacy_payload,
            summary="Legacy summary",
            limitations="Legacy run",
        )
        token_a = create_access_token(str(self.user_a.user_id))

        def override_get_db():
            db_s = self.SessionLocal()
            try:
                yield db_s
            finally:
                db_s.close()

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as client:
                r = client.get(f"/reports/{task.task_id}", headers={"Authorization": f"Bearer {token_a}"})
                self.assertEqual(r.status_code, 200)
                self.assertTrue(r.json()["report"]["fundamental_analysis"]["available"])
                dl = client.get(
                    f"/reports/{task.task_id}/download?format=markdown",
                    headers={"Authorization": f"Bearer {token_a}"},
                )
                self.assertEqual(dl.status_code, 200)
                self.assertIn("Infosys Limited", dl.text)
        finally:
            app.dependency_overrides.pop(get_db, None)

    def test_http_endpoints_auth_crud_download_and_isolation(self):
        token_a = create_access_token(str(self.user_a.user_id))
        token_b = create_access_token(str(self.user_b.user_id))
        ctx = _make_shared_context("INFY", "Infosys Limited", trend="up", weak_fundamentals=True)
        ctx.description = "Infosys Limited is a global leader in digital services and consulting."

        def override_get_db():
            db_s = self.SessionLocal()
            try:
                yield db_s
            finally:
                db_s.close()

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as client:
                # 1. Unauthenticated access rejected
                self.assertEqual(client.get("/reports").status_code, 401)
                self.assertEqual(client.post("/reports/generate", json={"ticker": "INFY"}).status_code, 401)

                # 2. Missing task_id & ticker returns 400
                self.assertEqual(
                    client.post("/reports/generate", headers={"Authorization": f"Bearer {token_a}"}, json={}).status_code,
                    400,
                )

                # 3. Generate full report via POST /reports/generate
                with patch(
                    "backend.app.supervisor.nodes.fetch_shared_market_context",
                    return_value=ctx,
                ), patch.object(
                    news_agent,
                    "fetch_live_news",
                    return_value=_sample_articles("negative"),
                ):
                    gen = client.post(
                        "/reports/generate",
                        headers={"Authorization": f"Bearer {token_a}"},
                        json={"ticker": "INFY", "market": "NSE", "period": "6mo"},
                    )
                self.assertEqual(gen.status_code, 201)
                body = gen.json()
                report_id = body["report_id"]
                task_id = body["task_id"]
                self.assertTrue(report_id)
                self.assertTrue(body["report"]["conflicting_findings"]["has_conflicts"])

                # 4. List reports for owner vs other user
                list_a = client.get("/reports", headers={"Authorization": f"Bearer {token_a}"})
                self.assertEqual(list_a.status_code, 200)
                self.assertEqual(len(list_a.json()), 1)
                self.assertEqual(list_a.json()[0]["report_id"], report_id)

                list_b = client.get("/reports", headers={"Authorization": f"Bearer {token_b}"})
                self.assertEqual(list_b.status_code, 200)
                self.assertEqual(len(list_b.json()), 0)

                # 5. Fetch by report_id & by task_id for owner; 403 for user_b
                get_ok = client.get(f"/api/reports/{report_id}", headers={"Authorization": f"Bearer {token_a}"})
                self.assertEqual(get_ok.status_code, 200)
                self.assertEqual(client.get(f"/reports/{task_id}", headers={"Authorization": f"Bearer {token_a}"}).status_code, 200)
                self.assertEqual(client.get(f"/reports/{report_id}", headers={"Authorization": f"Bearer {token_b}"}).status_code, 403)

                # 6. Regenerate from existing task_id works for owner, 403 for user_b
                self.assertEqual(
                    client.post(
                        "/reports/generate",
                        headers={"Authorization": f"Bearer {token_b}"},
                        json={"task_id": task_id},
                    ).status_code,
                    403,
                )
                regen = client.post(
                    "/reports/generate",
                    headers={"Authorization": f"Bearer {token_a}"},
                    json={"task_id": task_id, "use_llm": False},
                )
                self.assertEqual(regen.status_code, 201)
                self.assertEqual(regen.json()["report_id"], report_id)

                # 7. Download PDF & Markdown
                pdf_resp = client.get(
                    f"/reports/{report_id}/download?format=pdf",
                    headers={"Authorization": f"Bearer {token_a}"},
                )
                self.assertEqual(pdf_resp.status_code, 200)
                self.assertEqual(pdf_resp.headers["content-type"], "application/pdf")
                self.assertIn(".pdf", pdf_resp.headers["content-disposition"])
                self.assertTrue(pdf_resp.content.startswith(b"%PDF-"))

                md_resp = client.get(
                    f"/reports/{report_id}/download?format=markdown",
                    headers={"Authorization": f"Bearer {token_a}"},
                )
                self.assertEqual(md_resp.status_code, 200)
                self.assertIn("text/markdown", md_resp.headers["content-type"])
                self.assertIn(".md", md_resp.headers["content-disposition"])
                self.assertIn("# Stock Research Report: Infosys Limited (INFY)", md_resp.text)

                # Cross-user download forbidden
                self.assertEqual(
                    client.get(
                        f"/reports/{report_id}/download?format=pdf",
                        headers={"Authorization": f"Bearer {token_b}"},
                    ).status_code,
                    403,
                )

                # 8. Delete isolation & cleanup
                self.assertEqual(
                    client.delete(f"/reports/{report_id}", headers={"Authorization": f"Bearer {token_b}"}).status_code,
                    403,
                )
                self.assertEqual(
                    client.delete(f"/reports/{report_id}", headers={"Authorization": f"Bearer {token_a}"}).status_code,
                    200,
                )
                self.assertEqual(
                    client.get(f"/reports/{report_id}", headers={"Authorization": f"Bearer {token_a}"}).status_code,
                    404,
                )
        finally:
            app.dependency_overrides.pop(get_db, None)


if __name__ == "__main__":
    unittest.main()
