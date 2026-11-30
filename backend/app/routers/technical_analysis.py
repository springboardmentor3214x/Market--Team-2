
from fastapi import APIRouter, Depends, HTTPException

from backend.app.core.deps import get_current_user
from backend.app.models.user import User

from backend.app.agents.technical_analysis.service import (
    run_technical_analysis
)

from backend.app.agents.technical_analysis.schemas import (
    TechnicalAnalysisRequest,
    TechnicalAnalysisResponse
)


router = APIRouter(
    prefix="/technical-analysis",
    tags=["Technical Analysis"]
)


@router.post(
    "/analyze",
    response_model=TechnicalAnalysisResponse
)
def analyze_stock(
    request: TechnicalAnalysisRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Run technical analysis for the requested stock.

    Accepts historical OHLCV data from Module 2
    or fetches data from Alpha Vantage.
    Requires an authenticated user.
    """

    try:
        result = run_technical_analysis(
            symbol=request.symbol,
            outputsize=request.outputsize,
            historical_data=request.historical_data,
            data_source=request.data_source
        )

        return result

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except RuntimeError as error:
        raise HTTPException(
            status_code=502,
            detail=str(error)
        )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Technical analysis failed. Please try again."
        )
