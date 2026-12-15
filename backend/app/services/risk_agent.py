
import math
from typing import List, Optional, Sequence

import numpy as np
import pandas as pd

from backend.app.schemas.risk import (
    RiskAnalysisRequest,
    RiskAnalysisResponse,
)


# --------------------------------------------------
# 1. SECTOR RISK DEFINITIONS
# --------------------------------------------------

SECTOR_RISK_MAP = {
    "Technology": [
        "Rapid technology obsolescence, AI disruption, and intense global talent competition.",
        "Client IT budget cycles and foreign-exchange fluctuations on export revenues.",
    ],
    "Information Technology": [
        "Dependence on enterprise IT spending in North America and Europe.",
        "Currency exchange volatility and pricing pressure in digital transformation contracts.",
    ],
    "Energy": [
        "Exposure to crude oil, gas, and refining margin commodity price swings.",
        "Regulatory shifts toward decarbonization and environmental compliance.",
    ],
    "Financial Services": [
        "Sensitivity to central bank interest rate changes and credit/NPA cycles.",
        "Strict banking/NBFC regulatory oversight and capital adequacy requirements.",
    ],
    "Consumer Cyclical": [
        "Demand sensitivity to macroeconomic slowdowns and discretionary consumer spending.",
        "Supply-chain input cost inflation affecting operating margins.",
    ],
}


def normalize_sector(sector: Optional[str]) -> Optional[str]:
    """Normalize company sector names to supported sector categories."""

    if not sector:
        return None

    value = " ".join(sector.strip().lower().replace("_", " ").split())

    aliases = {
        "technology": "Technology",
        "information technology": "Information Technology",
        "information technology services": "Information Technology",
        "it services": "Information Technology",
        "software": "Technology",
        "software infrastructure": "Technology",
        "software application": "Technology",
        "semiconductors": "Technology",
        "semiconductor": "Technology",
        "energy": "Energy",
        "financial services": "Financial Services",
        "financial": "Financial Services",
        "consumer cyclical": "Consumer Cyclical",
    }

    return aliases.get(value, sector.strip())


# --------------------------------------------------
# 2. HISTORICAL VOLATILITY
# --------------------------------------------------

def calculate_historical_volatility(
    close_prices: Sequence[float],
) -> Optional[float]:

    series = pd.to_numeric(
        pd.Series(list(close_prices)),
        errors="coerce",
    ).dropna()

    series = series[
        np.isfinite(series) & (series > 0)
    ]

    if len(series) < 3:
        return None

    returns = series.pct_change().dropna()

    if len(returns) < 2:
        return None

    std_dev = float(returns.std(ddof=1))

    if not math.isfinite(std_dev):
        return None

    return round(std_dev * math.sqrt(252) * 100, 2)


# --------------------------------------------------
# 3. MAXIMUM DRAWDOWN
# --------------------------------------------------

def calculate_maximum_drawdown(
    close_prices: Sequence[float],
) -> Optional[float]:

    series = pd.to_numeric(
        pd.Series(list(close_prices)),
        errors="coerce",
    ).dropna()

    series = series[
        np.isfinite(series) & (series > 0)
    ]

    if len(series) < 2:
        return None

    rolling_peak = series.cummax()
    drawdowns = (rolling_peak - series) / rolling_peak

    max_dd = float(drawdowns.max())

    if not math.isfinite(max_dd):
        return None

    return round(max(0.0, min(1.0, max_dd)), 4)


# --------------------------------------------------
# 4. RISK ANALYSIS SERVICE
# --------------------------------------------------

class RiskAgentService:

    def analyze(
        self,
        request: RiskAnalysisRequest,
        company_name: Optional[str] = None,
        volatility_period: Optional[str] = None,
        observations_count: Optional[int] = None,
    ) -> RiskAnalysisResponse:

        warnings: List[str] = []
        limitations: List[str] = []

        volatility = request.historical_volatility
        drawdown = request.maximum_drawdown

        if volatility is None:
            limitations.append(
                "Historical volatility is unavailable."
            )

        if drawdown is None:
            limitations.append(
                "Maximum drawdown is unavailable."
            )

        risk_scores: List[int] = []

        if volatility is not None:
            if volatility < 15:
                risk_scores.append(1)
            elif volatility < 30:
                risk_scores.append(2)
            elif volatility < 50:
                risk_scores.append(3)
            else:
                risk_scores.append(4)

        if drawdown is not None:
            if drawdown < 0.10:
                risk_scores.append(1)
            elif drawdown < 0.20:
                risk_scores.append(2)
            elif drawdown < 0.35:
                risk_scores.append(3)
            else:
                risk_scores.append(4)

        if len(request.financial_risks) >= 2:
            risk_scores.append(3)

        if not risk_scores:
            overall_risk = "undetermined"
            warnings.append(
                "Insufficient numerical data to determine overall risk."
            )
        else:
            average_score = sum(risk_scores) / len(risk_scores)

            if average_score < 1.5:
                overall_risk = "low"
            elif average_score < 2.5:
                overall_risk = "moderate"
            elif average_score < 3.5:
                overall_risk = "high"
            else:
                overall_risk = "very_high"

        major_risks = list(
            dict.fromkeys(
                request.financial_risks + request.sector_risks
            )
        )

        if request.agent_conflicts:
            warnings.append(
                "Conflicting findings were detected across individual research agents."
            )

        if request.missing_data:
            limitations.extend(request.missing_data)

        alternative_scenarios = [
            "Downside scenario: Macroeconomic or sector headwinds could widen volatility and push drawdowns beyond historical levels.",
            "Base scenario: Price fluctuations remain consistent with observed historical volatility while fundamentals track recent trends.",
            "Upside/mitigation scenario: Earnings resilience or favourable corporate developments could reduce perceived risk over time.",
        ]

        if request.agent_conflicts:
            alternative_scenarios.insert(
                0,
                "Divergence scenario: Conflicting technical, fundamental, or news signals suggest elevated uncertainty until upcoming catalysts clarify direction.",
            )

        vol_txt = (
            f"{volatility:.2f}% annualized volatility"
            if volatility is not None
            else "unavailable volatility"
        )

        dd_txt = (
            f"{drawdown * 100:.2f}% maximum drawdown"
            if drawdown is not None
            else "unavailable maximum drawdown"
        )

        explanation = (
            f"Overall risk is assessed as "
            f"{overall_risk.replace('_', ' ').upper()} based on "
            f"{vol_txt} and {dd_txt}. "
            "This assessment summarizes historical market variability "
            "and cross-agent findings and is not a guarantee of future stock performance."
        )

        return RiskAnalysisResponse(
            ticker=request.ticker.upper().strip(),
            company_name=company_name,
            risk_level=overall_risk,
            historical_volatility=volatility,
            maximum_drawdown=drawdown,
            volatility_period=volatility_period,
            observations_count=observations_count,
            financial_risks=request.financial_risks,
            sector_risks=request.sector_risks,
            major_risks=major_risks,
            alternative_scenarios=alternative_scenarios,
            agent_conflicts=request.agent_conflicts,
            explanation=explanation,
            warnings=warnings,
            data_limitations=list(dict.fromkeys(limitations)),
        )


risk_agent = RiskAgentService()


# --------------------------------------------------
# 5. DATABASE-DRIVEN RISK ANALYSIS
# --------------------------------------------------

def run_risk_from_db(
    db,
    ticker: str,
    period: str = "1y",
) -> RiskAnalysisResponse:

    from backend.app.models.market_data import (
        HistoricalPrice,
        StockMetadata,
    )

    from backend.app.schemas.news import NewsAnalysisRequest
    from backend.app.schemas.technical import TechnicalAnalysisRequest

    from backend.app.services.fundamental_agent import (
        _normalize_yf_symbol,
        run_fundamental_from_db,
    )

    from backend.app.services.news_agent import news_agent
    from backend.app.services.technical_agent import technical_agent

    clean_ticker = ticker.upper().strip()
    yf_symbol = _normalize_yf_symbol(clean_ticker)

    company_name = clean_ticker
    sector = None

    close_prices: List[float] = []
    historical_records: List[dict] = []
    missing_data: List[str] = []

    # --------------------------------------------------
    # 5.1 Retrieve exact company metadata
    # --------------------------------------------------

    if db is not None:

        meta = (
            db.query(StockMetadata)
            .filter(StockMetadata.ticker == clean_ticker)
            .first()
        )

        if not meta and yf_symbol != clean_ticker:
            meta = (
                db.query(StockMetadata)
                .filter(StockMetadata.ticker == yf_symbol)
                .first()
            )

        if meta:
            company_name = meta.name or clean_ticker
            sector = meta.sector

    # --------------------------------------------------
    # 5.2 Retrieve exact ticker historical prices
    # --------------------------------------------------

    if db is not None:

        rows = (
            db.query(HistoricalPrice)
            .filter(HistoricalPrice.ticker == clean_ticker)
            .order_by(HistoricalPrice.date.asc())
            .all()
        )

        unique_rows = {}

        for row in rows:
            unique_rows[str(row.date)] = row

        rows = sorted(
            unique_rows.values(),
            key=lambda row: str(row.date),
        )

        for row in rows:

            values = [
                row.open,
                row.high,
                row.low,
                row.close,
                row.volume,
            ]

            if not all(
                value is not None and math.isfinite(float(value))
                for value in values
            ):
                continue

            close_value = float(row.close)

            if close_value <= 0:
                continue

            historical_records.append({
                "date": str(row.date),
                "open": float(row.open),
                "high": float(row.high),
                "low": float(row.low),
                "close": close_value,
                "volume": int(row.volume),
            })

            close_prices.append(close_value)

    # --------------------------------------------------
    # 5.3 Yahoo Finance metadata and history fallback
    # --------------------------------------------------

    needs_yahoo_metadata = not sector or company_name == clean_ticker
    needs_yahoo_history = len(close_prices) < 20

    if needs_yahoo_metadata or needs_yahoo_history:

        try:
            import yfinance as yf

            t_obj = yf.Ticker(yf_symbol)

            if needs_yahoo_history:

                hist_df = t_obj.history(period=period)

                if not hist_df.empty:

                    yahoo_records = []
                    yahoo_closes = []

                    for idx, row in hist_df.iterrows():

                        c_val = float(row["Close"])

                        if not math.isfinite(c_val) or c_val <= 0:
                            continue

                        yahoo_records.append({
                            "date": idx.strftime("%Y-%m-%d"),
                            "open": float(row["Open"]),
                            "high": float(row["High"]),
                            "low": float(row["Low"]),
                            "close": c_val,
                            "volume": int(row["Volume"]),
                        })

                        yahoo_closes.append(c_val)

                    if len(yahoo_closes) >= 20:
                        historical_records = yahoo_records
                        close_prices = yahoo_closes

            if needs_yahoo_metadata:

                info = t_obj.info or {}

                company_name = (
                    info.get("longName")
                    or info.get("shortName")
                    or company_name
                )

                sector = sector or info.get("sector")

        except Exception:
            if needs_yahoo_history and len(close_prices) < 20:
                missing_data.append(
                    "Yahoo Finance fallback could not retrieve sufficient historical data."
                )

    # --------------------------------------------------
    # 5.4 Validate historical data
    # --------------------------------------------------

    if len(close_prices) < 20:
        missing_data.append(
            f"Limited historical price series ({len(close_prices)} observations); "
            "at least 20 trading days are recommended for volatility analysis."
        )

    # --------------------------------------------------
    # 5.5 Calculate risk metrics
    # --------------------------------------------------

    volatility = calculate_historical_volatility(close_prices)
    max_drawdown = calculate_maximum_drawdown(close_prices)

    # --------------------------------------------------
    # 5.6 Fundamental Agent integration
    # --------------------------------------------------

    financial_risks: List[str] = []
    fundamental_signal = "INSUFFICIENT_DATA"

    try:

        fund_res = run_fundamental_from_db(db, clean_ticker)

        fundamental_signal = (
            (fund_res.signal or "INSUFFICIENT_DATA")
            .upper()
            .strip()
        )

        if fund_res.company_name:
            company_name = fund_res.company_name

        if (
            fund_res.debt_to_assets is not None
            and fund_res.debt_to_assets >= 0.6
        ):
            financial_risks.append(
                f"Elevated leverage: debt-to-assets ratio is "
                f"{fund_res.debt_to_assets * 100:.1f}%."
            )

        if (
            fund_res.net_margin_pct is not None
            and fund_res.net_margin_pct < 5
        ):
            financial_risks.append(
                f"Tight or negative profitability: net profit margin "
                f"is {fund_res.net_margin_pct}%."
            )

        if fund_res.roe is not None and fund_res.roe < 8:
            financial_risks.append(
                f"Subdued capital efficiency: Return on Equity "
                f"(ROE) is {fund_res.roe}%."
            )

        if fund_res.warnings:
            financial_risks.extend(fund_res.warnings)

        if fund_res.data_limitations:
            missing_data.extend(fund_res.data_limitations[:2])

    except Exception as exc:
        missing_data.append(
            f"Fundamental Agent integration failed: {str(exc)[:200]}"
        )

    # --------------------------------------------------
    # 5.7 Technical Agent integration
    # --------------------------------------------------

    tech_trend = "unknown"

    try:

        if historical_records:

            tech_res = technical_agent.analyze(
                TechnicalAnalysisRequest(
                    ticker=clean_ticker,
                    period=period,
                ),
                historical_records,
            )

            # TechnicalAnalysisResponse defines "signal", not "trend".
            raw_trend = str(
                tech_res.signal or ""
            ).lower().strip()

            if raw_trend in {"bullish", "upward", "uptrend"}:
                tech_trend = "bullish"

            elif raw_trend in {"bearish", "downward", "downtrend"}:
                tech_trend = "bearish"

            elif raw_trend in {"neutral", "insufficient_data"}:
                tech_trend = raw_trend

            else:
                tech_trend = raw_trend or "unknown"

    except Exception as exc:
        missing_data.append(
            f"Technical Agent integration failed: {str(exc)[:200]}"
        )

    # --------------------------------------------------
    # 5.8 News Agent integration
    # --------------------------------------------------

    news_sentiment = "insufficient_data"

    try:

        news_res = news_agent.analyze(
            NewsAnalysisRequest(
                ticker=clean_ticker,
                company_name=company_name,
                auto_fetch=True,
            ),
            db=db,
        )

        news_sentiment = str(
            news_res.overall_sentiment or "insufficient_data"
        ).lower().strip()

        if news_res.conflicting_reports:
            missing_data.append(
                f"News & Sentiment Agent flagged "
                f"{len(news_res.conflicting_reports)} "
                "conflicting/unconfirmed report(s)."
            )

    except Exception as exc:
        missing_data.append(
            f"News Agent integration failed: {str(exc)[:200]}"
        )

    # --------------------------------------------------
    # 5.9 Cross-agent conflict detection
    # --------------------------------------------------

    agent_conflicts: List[str] = []

    if (
        tech_trend == "bullish"
        and fundamental_signal in {"WEAK", "MIXED"}
    ):
        agent_conflicts.append(
            f"Technical vs. Fundamental conflict: Technical trend is bullish, "
            f"while Fundamental signal is {fundamental_signal}."
        )

    if (
        tech_trend == "bearish"
        and fundamental_signal == "STRONG"
    ):
        agent_conflicts.append(
            "Technical vs. Fundamental conflict: Technical momentum is "
            "bearish despite STRONG fundamentals."
        )

    if (
        tech_trend == "bullish"
        and news_sentiment in {"negative", "mixed"}
    ):
        agent_conflicts.append(
            f"Technical vs. News conflict: Price trend is bullish, "
            f"but news sentiment is {news_sentiment}."
        )

    if (
        fundamental_signal == "STRONG"
        and news_sentiment == "negative"
    ):
        agent_conflicts.append(
            "Fundamental vs. News conflict: Fundamentals are STRONG, "
            "while recent news sentiment is negative."
        )

    # --------------------------------------------------
    # 5.10 Sector risks
    # --------------------------------------------------

    normalized_sector = normalize_sector(sector)

    sector_risks = list(
        SECTOR_RISK_MAP.get(
            normalized_sector or "",
            [
                "General market, interest-rate, and macroeconomic "
                "cyclicality affecting equity valuations.",
                "Competitive and regulatory shifts within the "
                "company's operating industry.",
            ],
        )
    )

    # --------------------------------------------------
    # 5.11 Build Risk Analysis request
    # --------------------------------------------------

    req = RiskAnalysisRequest(
        ticker=clean_ticker,
        historical_volatility=volatility,
        maximum_drawdown=max_drawdown,
        financial_risks=financial_risks,
        sector_risks=sector_risks,
        agent_conflicts=agent_conflicts,
        missing_data=missing_data,
    )

    # --------------------------------------------------
    # 5.12 Return final response
    # --------------------------------------------------

    return risk_agent.analyze(
        req,
        company_name=company_name,
        volatility_period=(
            f"{period} ({len(close_prices)} trading days)"
            if close_prices
            else period
        ),
        observations_count=len(close_prices),
    )
