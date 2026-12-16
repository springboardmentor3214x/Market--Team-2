from backend.app.routers.auth import router as auth_router
from backend.app.routers.preferences import router as preferences_router
from backend.app.routers.watchlist import router as watchlist_router
from backend.app.routers.research import router as research_router
from backend.app.routers.stocks import router as stocks_router
from backend.app.routers.analysis import router as analysis_router
from backend.app.routers.technical_analysis import router as technical_analysis_router
from backend.app.routers.supervisor import router as supervisor_router

__all__ = [
    "auth_router",
    "preferences_router",
    "watchlist_router",
    "research_router",
    "stocks_router",
    "analysis_router",
    "technical_analysis_router",
    "supervisor_router",
]
