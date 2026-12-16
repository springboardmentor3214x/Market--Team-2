import math
from typing import List, Optional, Sequence

import numpy as np
import pandas as pd

from backend.app.schemas.risk import (
    RiskAnalysisRequest,
    RiskAnalysisResponse,
)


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


def calculate_historical_volatility(
    close_prices: Sequence[float],
    window: Optional[int] = None,
) -> Optional[float]:
    """
    Calculates annualized historical log-return volatility (%) matching the canonical
    Technical Analysis engine (sqrt(252) * 100, ddof=1) (R06).
    """
    series = pd.Series(list(close_prices), dtype="float64").dropna()
    series = series[series > 0]
    if len(series) < 2:
        return None

    log_returns = np.log(series / series.shift(1)).dropna()
    if window is not None and len(log_returns) >= window:
        log_returns = log_returns.iloc[-window:]
    if len(log_returns) < 2:
        return 0.0 if len(log_returns) == 1 and float(log_returns.iloc[0]) == 0.0 else None

    std_dev = float(log_returns.std(ddof=1))
    if math.isnan(std_dev):
        return None

    annualized_pct = std_dev * math.sqrt(252) * 100.0
    return round(annualized_pct, 2)


def calculate_maximum_drawdown(close_prices: Sequence[float]) -> Optional[float]:
    """
    Calculates maximum peak-to-trough drawdown as a fraction in [0.0, 1.0].
    """
    series = pd.Series(list(close_prices), dtype="float64").dropna()
    series = series[series > 0]
    if len(series) < 2:
        return None

    rolling_peak = series.cummax()
    drawdowns = (rolling_peak - series) / rolling_peak
    max_dd = float(drawdowns.max())
    if math.isnan(max_dd):
        return None

    return round(max(0.0, min(1.0, max_dd)), 4)


class RiskAgentService:
    """
    Module 3 - Risk Analysis Agent.
    Evaluates historical volatility, maximum drawdown, financial & sector risks,
    conflicting multi-agent findings, and data limitations.
    """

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
            limitations.append("Historical volatility is unavailable.")
        if drawdown is None:
            limitations.append("Maximum drawdown is unavailable.")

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
            warnings.append("Insufficient numerical data to determine overall risk.")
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

        major_risks = list(dict.fromkeys(request.financial_risks + request.sector_risks))

        if request.agent_conflicts:
            warnings.append("Conflicting findings were detected across individual research agents.")

        if request.missing_data:
            limitations.extend(request.missing_data)

        company_label = company_name or request.ticker.upper().strip()
        alternative_scenarios = [
            f"Downside scenario for {company_label}: Sector or earnings headwinds could amplify volatility above {volatility:.1f}% and deepen drawdowns."
            if volatility is not None
            else f"Downside scenario for {company_label}: Macro or sector headwinds could trigger sharper price drawdowns.",
            f"Base scenario for {company_label}: Price swings track observed historical variability while business metrics follow recent operating trends.",
            f"Upside/mitigation scenario for {company_label}: Resilient margins, lower leverage, or favourable corporate announcements could moderate risk.",
        ]
        if request.agent_conflicts:
            alternative_scenarios.insert(
                0,
                f"Divergence scenario for {company_label}: Conflicting signals across agents indicate elevated near-term uncertainty until upcoming catalysts resolve the disagreement.",
            )

        vol_txt = f"{volatility:.2f}% annualized volatility" if volatility is not None else "unavailable volatility"
        dd_pct = round(drawdown * 100, 2) if drawdown is not None else None
        dd_txt = f"{dd_pct:.2f}% maximum drawdown" if dd_pct is not None else "unavailable maximum drawdown"
        explanation = (
            f"Overall risk is assessed as {overall_risk.replace('_', ' ').upper()} based on {vol_txt} "
            f"and {dd_txt}. This assessment summarizes historical market variability and cross-agent findings "
            "and is not a guarantee of future stock performance."
        )
        risk_basis = (
            "Scoring basis: Volatility (<15%=1, <30%=2, <50%=3, >=50%=4), "
            "Max Drawdown (<10%=1, <20%=2, <35%=3, >=35%=4), and >=2 financial risk flags (=3). "
            "Average score: low (<1.5), moderate (<2.5), high (<3.5), very_high (>=3.5)."
        )

        return RiskAnalysisResponse(
            ticker=request.ticker.upper().strip(),
            company_name=company_name,
            risk_level=overall_risk,  # type: ignore[arg-type]
            historical_volatility=volatility,
            maximum_drawdown=drawdown,
            maximum_drawdown_pct=dd_pct,
            volatility_period=volatility_period,
            observations_count=observations_count,
            financial_risks=request.financial_risks,
            sector_risks=request.sector_risks,
            major_risks=major_risks,
            alternative_scenarios=alternative_scenarios,
            agent_conflicts=request.agent_conflicts,
            explanation=explanation,
            risk_basis=risk_basis,
            warnings=warnings,
            data_limitations=list(dict.fromkeys(limitations)),
        )


risk_agent = RiskAgentService()


def run_risk_from_db(db, ticker: str, period: str = "1y") -> RiskAnalysisResponse:
    """
    DB- and multi-agent-driven Risk Analysis:
      1. Reads historical prices from DB (with yfinance fallback if missing).
      2. Computes annualized historical volatility and maximum drawdown in Python.
      3. Runs Fundamental, Technical, and News agents to detect financial risks and cross-agent conflicts.
    """
    from backend.app.models.market_data import HistoricalPrice, StockMetadata
    from backend.app.schemas.news import NewsAnalysisRequest
    from backend.app.services.fundamental_agent import run_fundamental_from_db
    from backend.app.services.news_agent import news_agent
    from backend.app.services.supervisor_market_context import (
        filter_prices_by_period,
        resolve_ticker_and_market,
    )
    from backend.app.services.technical_agent import technical_agent
    from backend.app.schemas.technical import TechnicalAnalysisRequest

    clean_ticker = ticker.upper().strip()
    _, yf_symbol, resolved_market = resolve_ticker_and_market(clean_ticker)
    if resolved_market in {"NSE", "BSE"}:
        candidate_tickers = [yf_symbol]
    else:
        candidate_tickers = list(dict.fromkeys([clean_ticker, yf_symbol, clean_ticker.split(".")[0]]))

    company_name = clean_ticker
    sector = None
    close_prices: List[float] = []
    historical_records: List[dict] = []
    missing_data: List[str] = []

    if db is not None:
        meta = db.query(StockMetadata).filter(StockMetadata.ticker.in_(candidate_tickers)).first()
        if meta:
            company_name = meta.name or clean_ticker
            sector = meta.sector

        rows = (
            db.query(HistoricalPrice)
            .filter(HistoricalPrice.ticker.in_(candidate_tickers))
            .order_by(HistoricalPrice.date.asc())
            .all()
        )
        raw_records = [
            {
                "date": str(r.date),
                "open": float(r.open),
                "high": float(r.high),
                "low": float(r.low),
                "close": float(r.close),
                "volume": int(r.volume),
            }
            for r in rows
        ]
        historical_records = filter_prices_by_period(raw_records, period)
        close_prices = [float(r["close"]) for r in historical_records]

    # Live yfinance fallback when DB has fewer than 20 historical prices
    if len(close_prices) < 20:
        try:
            import yfinance as yf

            t_obj = yf.Ticker(yf_symbol)
            hist_df = t_obj.history(period=period)
            if hist_df.empty and resolved_market not in {"NSE", "BSE"} and yf_symbol != clean_ticker:
                t_obj = yf.Ticker(clean_ticker)
                hist_df = t_obj.history(period=period)

            if not hist_df.empty:
                historical_records = []
                close_prices = []
                for idx, row in hist_df.iterrows():
                    c_val = float(row["Close"])
                    historical_records.append(
                        {
                            "date": idx.strftime("%Y-%m-%d"),
                            "open": float(row["Open"]),
                            "high": float(row["High"]),
                            "low": float(row["Low"]),
                            "close": c_val,
                            "volume": int(row["Volume"]),
                        }
                    )
                    close_prices.append(c_val)

            if not sector or company_name == clean_ticker:
                info = t_obj.info or {}
                company_name = info.get("longName") or info.get("shortName") or company_name
                sector = sector or info.get("sector")
        except Exception:
            pass

    if len(close_prices) < 20:
        missing_data.append(
            f"Limited historical price series ({len(close_prices)} observation(s)); at least 20 trading days are recommended for volatility analysis."
        )

    volatility = calculate_historical_volatility(close_prices)
    max_drawdown = calculate_maximum_drawdown(close_prices)

    # Cross-check Fundamental Agent
    financial_risks: List[str] = []
    fundamental_signal = "INSUFFICIENT_DATA"
    try:
        fund_res = run_fundamental_from_db(db, clean_ticker)
        fundamental_signal = fund_res.signal or "INSUFFICIENT_DATA"
        if fund_res.company_name:
            company_name = fund_res.company_name
        if fund_res.debt_to_assets is not None and fund_res.debt_to_assets >= 0.6:
            financial_risks.append(
                f"Elevated leverage: debt-to-assets ratio is {round(fund_res.debt_to_assets * 100, 1)}%."
            )
        if fund_res.net_margin_pct is not None and fund_res.net_margin_pct < 5:
            financial_risks.append(
                f"Tight or negative profitability: net profit margin is {fund_res.net_margin_pct}%."
            )
        if fund_res.roe is not None and fund_res.roe < 8:
            financial_risks.append(
                f"Subdued capital efficiency: Return on Equity (ROE) is {fund_res.roe}%."
            )
        if getattr(fund_res, "revenue_growth_pct", None) is not None and fund_res.revenue_growth_pct < 0:
            financial_risks.append(
                f"Declining top-line performance: revenue contracted by {abs(fund_res.revenue_growth_pct)}% vs prior period."
            )
        if getattr(fund_res, "earnings_growth_pct", None) is not None and fund_res.earnings_growth_pct < 0:
            financial_risks.append(
                f"Declining earnings performance: net income dropped by {abs(fund_res.earnings_growth_pct)}% vs prior period."
            )
        if fund_res.warnings:
            financial_risks.extend(fund_res.warnings)
        if fund_res.data_limitations:
            missing_data.extend(fund_res.data_limitations[:2])
    except Exception:
        missing_data.append("Fundamental agent metrics could not be retrieved.")

    # Cross-check Technical Agent
    tech_trend = "unknown"
    try:
        if historical_records:
            tech_res = technical_agent.analyze(
                TechnicalAnalysisRequest(ticker=clean_ticker, period=period),
                historical_records,
            )
            tech_trend = getattr(tech_res, "signal", None) or getattr(tech_res, "trend", "unknown")
    except Exception:
        pass

    # Cross-check News Sentiment Agent
    news_sentiment = "insufficient_data"
    try:
        news_res = news_agent.analyze(
            NewsAnalysisRequest(ticker=clean_ticker, company_name=company_name, auto_fetch=True),
            db=db,
        )
        news_sentiment = news_res.overall_sentiment
        if news_res.conflicting_reports:
            missing_data.append(
                f"News & Sentiment Agent flagged {len(news_res.conflicting_reports)} conflicting/unconfirmed report(s)."
            )
    except Exception:
        pass

    # Detect cross-agent conflicts
    agent_conflicts: List[str] = []
    if tech_trend == "bullish" and fundamental_signal in {"WEAK", "MIXED"}:
        agent_conflicts.append(
            f"Technical vs. Fundamental conflict: Technical trend is bullish, while Fundamental signal is {fundamental_signal}."
        )
    if tech_trend == "bearish" and fundamental_signal == "STRONG":
        agent_conflicts.append(
            "Technical vs. Fundamental conflict: Technical momentum is bearish despite STRONG fundamentals."
        )
    if tech_trend == "bullish" and news_sentiment in {"negative", "mixed"}:
        agent_conflicts.append(
            f"Technical vs. News conflict: Price trend is bullish, but news sentiment is {news_sentiment}."
        )
    if fundamental_signal == "STRONG" and news_sentiment == "negative":
        agent_conflicts.append(
            "Fundamental vs. News conflict: Fundamentals are STRONG, while recent news sentiment is negative."
        )

    sector_risks = list(
        SECTOR_RISK_MAP.get(
            sector or "",
            [
                "General market, interest-rate, and macroeconomic cyclicality affecting equity valuations.",
                "Competitive and regulatory shifts within the company's operating industry.",
            ],
        )
    )

    req = RiskAnalysisRequest(
        ticker=clean_ticker,
        historical_volatility=volatility,
        maximum_drawdown=max_drawdown,
        financial_risks=financial_risks,
        sector_risks=sector_risks,
        agent_conflicts=agent_conflicts,
        missing_data=missing_data,
    )

    return risk_agent.analyze(
        req,
        company_name=company_name,
        volatility_period=f"{period} ({len(close_prices)} trading days)" if close_prices else period,
        observations_count=len(close_prices),
    )
