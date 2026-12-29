import os
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.config import (
    _load_cors_origins,
    _load_secret_key,
    normalize_database_url,
)
from backend.app.db.session import Base, get_db
from backend.app.services.news_agent import news_agent
from backend.main import app
from backend.tests.test_supervisor_integration import (
    _make_shared_context,
    _sample_articles,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class TestModule10IntegrationAndDeployment(unittest.TestCase):
    """Module 10 (Member 4): End-to-end integration, security config, health probes, and deployment checks."""

    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        def override_get_db():
            db_session = self.SessionLocal()
            try:
                yield db_session
            finally:
                db_session.close()

        app.dependency_overrides[get_db] = override_get_db

    def tearDown(self):
        app.dependency_overrides.pop(get_db, None)
        self.engine.dispose()

    def test_health_and_readiness_endpoints(self):
        with TestClient(app) as client:
            health_resp = client.get("/health")
            self.assertEqual(health_resp.status_code, 200)
            health_data = health_resp.json()
            self.assertEqual(health_data["status"], "ok")
            self.assertIn(health_data["database"], {"connected", "unavailable"})
            # Security response headers present
            self.assertEqual(health_resp.headers.get("x-content-type-options"), "nosniff")
            self.assertEqual(health_resp.headers.get("x-frame-options"), "DENY")
            self.assertEqual(
                health_resp.headers.get("referrer-policy"),
                "strict-origin-when-cross-origin",
            )
            self.assertIn("camera=()", health_resp.headers.get("permissions-policy", ""))

            root_resp = client.get("/")
            self.assertEqual(root_resp.status_code, 200)
            modules = root_resp.json().get("modules", [])
            self.assertTrue(any("Module 6" in m for m in modules))
            self.assertTrue(any("Module 9" in m for m in modules))
            self.assertTrue(any("Module 10" in m for m in modules))

            with patch("backend.main._check_database_ready", return_value=True):
                ready_ok = client.get("/health/ready")
                self.assertEqual(ready_ok.status_code, 200)
                self.assertEqual(ready_ok.json()["status"], "ready")

            with patch("backend.main._check_database_ready", return_value=False):
                ready_fail = client.get("/health/ready")
                self.assertEqual(ready_fail.status_code, 503)
                self.assertEqual(ready_fail.json()["status"], "unavailable")

    def test_production_config_hardening(self):
        self.assertEqual(
            normalize_database_url("postgres://user:pass@host:5432/db"),
            "postgresql+psycopg2://user:pass@host:5432/db",
        )
        self.assertEqual(
            normalize_database_url("sqlite:///./stock_research_db.sqlite"),
            "sqlite:///./stock_research_db.sqlite",
        )

        with patch.dict(os.environ, {"ENVIRONMENT": "production", "SECRET_KEY": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                _load_secret_key()

        with patch.dict(
            os.environ,
            {"ENVIRONMENT": "production", "SECRET_KEY": "prod-super-secret-value"},
            clear=False,
        ):
            self.assertEqual(_load_secret_key(), "prod-super-secret-value")

        with patch.dict(
            os.environ,
            {"CORS_ORIGINS": "*, https://app.example.com, http://localhost:5173"},
            clear=False,
        ):
            origins = _load_cors_origins()
            self.assertNotIn("*", origins)
            self.assertEqual(origins, ["https://app.example.com", "http://localhost:5173"])

    def test_cors_preflight_allows_configured_origin_and_blocks_unknown(self):
        with TestClient(app) as client:
            allowed_origin = "http://localhost:5173"
            ok_preflight = client.options(
                "/health",
                headers={
                    "Origin": allowed_origin,
                    "Access-Control-Request-Method": "GET",
                },
            )
            self.assertEqual(ok_preflight.status_code, 200)
            self.assertEqual(ok_preflight.headers.get("access-control-allow-origin"), allowed_origin)

            bad_preflight = client.options(
                "/health",
                headers={
                    "Origin": "https://evil.untrusted.example",
                    "Access-Control-Request-Method": "GET",
                },
            )
            self.assertNotEqual(
                bad_preflight.headers.get("access-control-allow-origin"),
                "https://evil.untrusted.example",
            )

    def test_frontend_has_no_hardcoded_localhost_urls_outside_api_client(self):
        src_dir = PROJECT_ROOT / "src"
        pattern = re.compile(r"https?://(?:localhost|127\.0\.0\.1):8000")
        offenders = []
        for path in src_dir.rglob("*.js*"):
            if path.name == "api.js":
                continue
            content = path.read_text(encoding="utf-8")
            if pattern.search(content):
                offenders.append(str(path.relative_to(PROJECT_ROOT)))
        self.assertEqual(offenders, [], f"Hardcoded backend URLs found in: {offenders}")

    def test_deployment_artifacts_exist(self):
        expected_files = [
            "Dockerfile.backend",
            "Dockerfile.frontend",
            "docker-compose.yml",
            "nginx.conf",
            ".dockerignore",
            "vercel.json",
            "render.yaml",
            "DEPLOYMENT.md",
            ".github/workflows/ci.yml",
        ]
        for rel_path in expected_files:
            self.assertTrue((PROJECT_ROOT / rel_path).is_file(), f"Missing deployment artifact: {rel_path}")

    def test_complete_end_to_end_workflow_with_isolation_and_exports(self):
        """
        PDF Section 4 Part B complete application workflow:
        register -> login -> watchlist -> supervisor research -> task status ->
        Module 8 report generation -> PDF & Markdown download -> cross-user isolation.
        """
        ctx = _make_shared_context("INFY", "Infosys Limited", trend="up")

        with TestClient(app) as client:
            # 1. Register User A & User B
            reg_a = client.post(
                "/register",
                json={"email": "deploy_a@example.com", "password": "SecurePass@2026"},
            )
            self.assertEqual(reg_a.status_code, 201)
            reg_b = client.post(
                "/register",
                json={"email": "deploy_b@example.com", "password": "SecurePass@2026"},
            )
            self.assertEqual(reg_b.status_code, 201)

            # 2. Login User A & User B
            login_a = client.post(
                "/login",
                json={"email": "deploy_a@example.com", "password": "SecurePass@2026"},
            )
            self.assertEqual(login_a.status_code, 200)
            token_a = login_a.json()["access_token"]
            headers_a = {"Authorization": f"Bearer {token_a}"}

            login_b = client.post(
                "/login",
                json={"email": "deploy_b@example.com", "password": "SecurePass@2026"},
            )
            self.assertEqual(login_b.status_code, 200)
            headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

            # 3. User A saves stock to watchlist
            wl_add = client.post(
                "/watchlist",
                headers=headers_a,
                json={"ticker_symbol": "INFY", "company_name": "Infosys Limited"},
            )
            self.assertIn(wl_add.status_code, (200, 201))
            wl_list_a = client.get("/watchlist", headers=headers_a)
            self.assertEqual(wl_list_a.status_code, 200)
            self.assertEqual(len(wl_list_a.json()), 1)
            wl_list_b = client.get("/watchlist", headers=headers_b)
            self.assertEqual(wl_list_b.status_code, 200)
            self.assertEqual(len(wl_list_b.json()), 0)

            # 4. Run Supervisor workflow via POST /api/research
            with patch(
                "backend.app.supervisor.nodes.fetch_shared_market_context",
                return_value=ctx,
            ), patch.object(
                news_agent,
                "fetch_live_news",
                return_value=_sample_articles("positive"),
            ):
                research_resp = client.post(
                    "/api/research",
                    headers=headers_a,
                    json={"company_name": "Infosys Limited", "ticker": "INFY", "market": "NSE"},
                )
            self.assertEqual(research_resp.status_code, 200)
            research_data = research_resp.json()
            self.assertEqual(research_data["workflow_status"], "completed")
            task_id = research_data["task_id"]
            self.assertIsNotNone(task_id)

            # 5. Poll task status
            status_resp = client.get(f"/api/research/{task_id}/status", headers=headers_a)
            self.assertEqual(status_resp.status_code, 200)
            self.assertEqual(status_resp.json()["status"], "COMPLETED")

            # 6. Generate consolidated Module 8 report from task_id
            gen_resp = client.post(
                "/api/reports/generate",
                headers=headers_a,
                json={"task_id": task_id, "use_llm": False},
            )
            self.assertEqual(gen_resp.status_code, 201)
            report_body = gen_resp.json()
            self.assertEqual(report_body["report"]["company_overview"]["ticker"], "INFY")
            report_id = report_body["report_id"]

            # 7. Download PDF and Markdown reports
            pdf_resp = client.get(f"/api/reports/{report_id}/download?format=pdf", headers=headers_a)
            self.assertEqual(pdf_resp.status_code, 200)
            self.assertEqual(pdf_resp.headers["content-type"], "application/pdf")
            self.assertTrue(pdf_resp.content.startswith(b"%PDF-"))

            md_resp = client.get(f"/api/reports/{report_id}/download?format=markdown", headers=headers_a)
            self.assertEqual(md_resp.status_code, 200)
            self.assertIn("Infosys", md_resp.text)

            # 8. Cross-user access control: User B cannot view/download User A's task or report
            self.assertEqual(
                client.get(f"/api/research/{task_id}/status", headers=headers_b).status_code,
                403,
            )
            self.assertEqual(
                client.get(f"/api/reports/{report_id}", headers=headers_b).status_code,
                403,
            )
            self.assertEqual(
                client.get(f"/api/reports/{report_id}/download?format=pdf", headers=headers_b).status_code,
                403,
            )
