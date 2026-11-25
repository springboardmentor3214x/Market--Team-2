import os
import sys
from logging.config import fileConfig
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, pool
from alembic import context

# ── Add project root to Python path ──────────────────────────────────────────
# Allows "from models import Base" and "from database import Base" to work
PROJECT_ROOT = str(Path(__file__).resolve().parents[1])
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# ── Load .env file ────────────────────────────────────────────────────────────
load_dotenv(Path(PROJECT_ROOT) / ".env")

# ── Alembic config ────────────────────────────────────────────────────────────
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# ── Import Base from root-level models.py ────────────────────────────────────
# Root models.py defines ALL tables using database.Base:
#   Module 1: User, Watchlist, ResearchHistory
#   Module 2: Company, StockPrice, FinancialStatement
#   Module 3: ResearchTask, AgentResult, SourceDocument, ResearchReport
import models  # registers all models into database.Base  # noqa: F401
from database import Base

target_metadata = Base.metadata  # ← captures ALL tables

# ── Offline mode ──────────────────────────────────────────────────────────────
def run_migrations_offline() -> None:
    url = os.getenv("DATABASE_URL")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()

# ── Online mode ───────────────────────────────────────────────────────────────
def run_migrations_online() -> None:
    db_url = os.getenv("DATABASE_URL")

    if not db_url:
        raise ValueError("DATABASE_URL not set. Check your .env file.")

    connectable = create_engine(db_url, poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )
        with context.begin_transaction():
            context.run_migrations()

# ── Entry point ───────────────────────────────────────────────────────────────
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()