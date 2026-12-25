
# backend/app/services/fundamental_agent.py

"""
Fundamental Analysis Agent — DB-driven upgrade.

Calculates financial ratios from provided data, identifies limitations,
and returns structured FundamentalAnalysisResponse.

Design rules (from Module 3 spec):
  1. All calculations use Python arithmetic — no LLM doing math.
  2. Missing data → recorded in data_limitations, never fabricated.
  3. Output matches FundamentalAnalysisResponse schema exactly.
"""

from typing import Optional

from backend.app.schemas.fundamental import (
    FundamentalAnalysisRequest,
    FundamentalAnalysisResponse,
)


# ── Pure calculation functions (independently testable) ───────────────────────

def _safe_divide(
    numerator: Optional[float],
    denominator: Optional[float]
) -> Optional[float]:
    """Returns None instead of raising ZeroDivisionError."""
    if numerator is None or denominator is None or denominator == 0:
        return None
    return round(numerator / denominator, 4)


def _calc_net_margin(
    revenue: Optional[float],
    net_income: Optional[float]
) -> Optional[float]:
    return _safe_divide(net_income, revenue)


def _calc_roe(
    net_income: Optional[float],
    equity: Optional[float]
) -> Optional[float]:
    return _safe_divide(net_income, equity)


def _calc_debt_to_assets(
    total_debt: Optional[float],
    total_assets: Optional[float]
) -> Optional[float]:
    return _safe_divide(total_debt, total_assets)


def _calc_debt_to_equity(
    total_debt: Optional[float],
    equity: Optional[float]
) -> Optional[float]:
    return _safe_divide(total_debt, equity)


def _calc_asset_turnover(
    revenue: Optional[float],
    total_assets: Optional[float]
) -> Optional[float]:
    return _safe_divide(revenue, total_assets)


def _determine_signal(
    net_margin: Optional[float],
    roe: Optional[float],
    debt_to_assets: Optional[float],
) -> str:
    """
    Rule-based fundamental signal.
    Returns: STRONG, MODERATE, WEAK, MIXED, or INSUFFICIENT_DATA.
    """
    scores = []

    if net_margin is not None:
        scores.append(1 if net_margin > 0.10 else (0 if net_margin > 0 else -1))

    if roe is not None:
        scores.append(1 if roe > 0.15 else (0 if roe > 0 else -1))

    if debt_to_assets is not None:
        scores.append(1 if debt_to_assets < 0.4 else (0 if debt_to_assets < 0.7 else -1))

    if not scores:
        return "INSUFFICIENT_DATA"

    avg = sum(scores) / len(scores)

    if avg >= 0.6:
        return "STRONG"
    if avg >= 0.2:
        return "MODERATE"
    if avg >= -0.2:
        return "MIXED"

    return "WEAK"


def _build_profitability_summary(
    net_margin: Optional[float],
    roe: Optional[float],
    asset_turnover: Optional[float],
    ticker: str,
) -> Optional[str]:
    parts = []

    if net_margin is not None:
        pct = round(net_margin * 100, 2)
        level = "strong" if net_margin > 0.10 else (
            "moderate" if net_margin > 0.03 else "low"
        )
        parts.append(f"Net profit margin is {pct}% ({level}).")

    if roe is not None:
        pct = round(roe * 100, 2)
        level = "efficient" if roe > 0.15 else (
            "adequate" if roe > 0.05 else "weak"
        )
        parts.append(
            f"Return on equity is {pct}% — management is {level} at generating returns."
        )

    if asset_turnover is not None:
        parts.append(
            f"Asset turnover is {round(asset_turnover, 2)}, "
            f"indicating how efficiently {ticker} uses its assets."
        )

    return " ".join(parts) if parts else None


def _build_stability_summary(
    debt_to_assets: Optional[float],
    debt_to_equity: Optional[float],
    total_debt: Optional[float],
    total_assets: Optional[float],
) -> Optional[str]:
    parts = []

    if debt_to_assets is not None:
        pct = round(debt_to_assets * 100, 2)
        level = "low" if debt_to_assets < 0.4 else (
            "moderate" if debt_to_assets < 0.7 else "high"
        )
        parts.append(f"Debt-to-assets ratio is {pct}% ({level} leverage).")

    if debt_to_equity is not None:
        level = "conservative" if debt_to_equity < 0.5 else (
            "moderate" if debt_to_equity < 2.0 else "highly leveraged"
        )
        parts.append(
            f"Debt-to-equity ratio is {round(debt_to_equity, 2)} — company is {level}."
        )

    return " ".join(parts) if parts else None


def _build_historical_comparison(
    net_margin: Optional[float],
    roe: Optional[float]
) -> str:
    """
    Builds a qualitative historical context note.
    Full YoY comparison requires multi-period data (Module 4 scope).
    """
    if net_margin is None and roe is None:
        return "Historical comparison unavailable — insufficient financial data provided."

    notes = []

    if net_margin is not None:
        if net_margin > 0.15:
            notes.append(
                "Net margin exceeds 15%, which is above average for most sectors."
            )
        elif net_margin < 0:
            notes.append(
                "Negative net margin indicates the company is currently unprofitable."
            )

    if roe is not None:
        if roe > 0.20:
            notes.append(
                "ROE above 20% suggests strong capital efficiency relative to industry benchmarks."
            )
        elif roe < 0:
            notes.append(
                "Negative ROE indicates shareholders' equity erosion."
            )

    notes.append(
        "Full year-over-year comparison requires multi-period financial data "
        "and will be available in the consolidated report (Module 4)."
    )

    return " ".join(notes)


# ── Agent class ───────────────────────────────────────────────────────────────

FUNDAMENTAL_THRESHOLD_DOC = (
    "Thresholds: STRONG (avg score >= 0.6), MODERATE (>= 0.2), MIXED (>= -0.2), WEAK (< -0.2); "
    "scoring Net Margin (>10% = +1, >0% = 0, <=0% = -1), ROE (>15% = +1, >0% = 0, <=0% = -1), "
    "Debt/Assets (<40% = +1, <70% = 0, >=70% = -1)."
)


class FundamentalAgentService:

    def analyze(
        self,
        request: FundamentalAnalysisRequest
    ) -> FundamentalAnalysisResponse:

        warnings = []
        limitations = []

        # ── Step 1: Calculate all ratios ──────────────────────────────────────

        net_margin = _calc_net_margin(request.revenue, request.net_income)
        roe = _calc_roe(request.net_income, request.shareholders_equity)
        debt_to_assets = _calc_debt_to_assets(
            request.total_debt, request.total_assets
        )
        debt_to_equity = _calc_debt_to_equity(
            request.total_debt, request.shareholders_equity
        )
        asset_turnover = _calc_asset_turnover(
            request.revenue, request.total_assets
        )

        # Handle negative or zero shareholders' equity cleanly (B23)
        if (
            request.shareholders_equity is not None
            and request.shareholders_equity < 0
        ):
            roe = None
            debt_to_equity = None
            warnings.append(
                "Shareholders' equity is negative — ROE and debt-to-equity "
                "ratios are omitted as not meaningful."
            )

        # Use provided ratios if direct calculation isn't possible
        final_pe = request.pe_ratio
        final_pb = request.pb_ratio
        final_roe_pct: Optional[float] = None

        if roe is not None:
            final_roe_pct = round(roe * 100, 2)
        elif (
            request.roe is not None
            and (
                request.shareholders_equity is None
                or request.shareholders_equity > 0
            )
        ):
            final_roe_pct = request.roe

        # ── Step 2: Track data limitations ───────────────────────────────────

        if request.revenue is None:
            limitations.append(
                "Revenue not provided — net margin cannot be calculated."
            )

        if request.net_income is None:
            limitations.append(
                "Net income not provided — profitability metrics are limited."
            )

        if (
            request.shareholders_equity is None
            or request.shareholders_equity <= 0
        ):
            limitations.append(
                "Shareholders equity not provided or non-positive — "
                "ROE and debt-to-equity unavailable."
            )

        if request.total_assets is None or request.total_assets == 0:
            limitations.append(
                "Total assets not provided — debt-to-assets and asset turnover unavailable."
            )

        if request.total_debt is None:
            limitations.append(
                "Total debt not provided — financial stability metrics are limited."
            )

        if final_pe is None:
            limitations.append(
                "P/E ratio not provided — valuation relative to earnings unavailable."
            )

        if final_pb is None:
            limitations.append(
                "P/B ratio not provided — valuation relative to book value unavailable."
            )

        # ── Step 3: Validation warnings ──────────────────────────────────────

        if request.revenue is not None and request.revenue == 0:
            warnings.append(
                "Revenue is zero — margin calculations not meaningful."
            )

        if (
            request.total_debt is not None
            and request.total_assets is not None
        ):
            if request.total_debt > request.total_assets:
                warnings.append(
                    "Total debt exceeds total assets — company is technically insolvent."
                )

        if net_margin is not None and net_margin < -0.5:
            warnings.append(
                "Net margin below -50% — severe profitability concerns."
            )

        # ── Step 4: Build human-readable summaries ───────────────────────────

        profitability_summary = _build_profitability_summary(
            net_margin, roe, asset_turnover, request.ticker
        )

        financial_stability = _build_stability_summary(
            debt_to_assets,
            debt_to_equity,
            request.total_debt,
            request.total_assets
        )

        historical_note = _build_historical_comparison(net_margin, roe)

        # ── Step 5: Determine peer comparison note ──────────────────────────

        peer_note = (
            "Peer comparison requires sector benchmark data from comparable companies."
        )

        signal = _determine_signal(
            net_margin, roe, debt_to_assets
        )

        return FundamentalAnalysisResponse(
            ticker=request.ticker,
            company_name=request.company_name,
            signal=signal,
            revenue=request.revenue,
            net_income=request.net_income,
            total_assets=request.total_assets,
            total_debt=request.total_debt,
            shareholders_equity=request.shareholders_equity,
            profitability_summary=profitability_summary,
            financial_stability=financial_stability,
            pe_ratio=final_pe,
            pb_ratio=final_pb,
            roe=final_roe_pct,
            net_margin_pct=(
                round(net_margin * 100, 2)
                if net_margin is not None else None
            ),
            debt_to_assets=(
                round(debt_to_assets, 4)
                if debt_to_assets is not None else None
            ),
            debt_to_equity=(
                round(debt_to_equity, 4)
                if debt_to_equity is not None else None
            ),
            asset_turnover=(
                round(asset_turnover, 4)
                if asset_turnover is not None else None
            ),
            historical_comparison=historical_note,
            peer_comparison=peer_note,
            threshold_basis=FUNDAMENTAL_THRESHOLD_DOC,
            warnings=warnings,
            data_limitations=limitations,
        )


fundamental_agent = FundamentalAgentService()


# ═══════════════════════════════════════════════════════════════════════════════
# DB-DRIVEN ENTRY POINT (added for Module 3 Priority 1)
# ═══════════════════════════════════════════════════════════════════════════════

import sys
import os as _os

# Ensure project root (Market--Team-2/) is on path so root-level modules load
_PROJECT_ROOT = _os.path.abspath(
    _os.path.join(
        _os.path.dirname(__file__), "..", "..", "..", ".."
    )
)

if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)


def _safe_get(data: dict, *keys) -> Optional[float]:
    """
    Flexible key lookup for JSONB financial data.
    yfinance stores fields under different key names — this handles all variants.
    Returns None (never raises) if no key matches or value is non-numeric.
    """
    for k in keys:
        val = data.get(k)

        if val is not None:
            try:
                return float(val)
            except (ValueError, TypeError):
                continue

    return None


def _normalize_yf_symbol(ticker: str) -> str:
    clean = ticker.upper().strip()

    if "." not in clean and clean in {
        "INFY", "TCS", "RELIANCE", "HDFCBANK", "TATAMOTORS"
    }:
        return f"{clean}.NS"

    return clean


def _extract_yf_periods(df, max_periods: int = 2) -> list:
    """Extracts up to max_periods (date_str, dict) columns from a yfinance statement DataFrame."""

    if df is None or getattr(df, "empty", True):
        return []

    periods = []

    for col in list(df.columns)[:max_periods]:
        series = df[col].dropna()

        data = {
            str(k): float(v)
            for k, v in series.items()
            if v is not None
        }

        if data:
            periods.append((str(col)[:10], data))

    return periods


def run_fundamental_from_periods(
    db,
    ticker: str,
    company_name: Optional[str],
    sector: Optional[str],
    currency: Optional[str],
    data_source: Optional[str],
    pe_ratio: Optional[float],
    pb_ratio: Optional[float],
    market_cap: Optional[float],
    income_periods: list,
    balance_periods: list,
    has_meta: bool = True,
) -> FundamentalAnalysisResponse:
    """
    Shared Fundamental Analysis pipeline used by BOTH standalone
    /analysis/fundamental/{ticker} and the LangGraph Supervisor.
    """

    from datetime import date as _date, datetime as _dt
    from backend.app.models.market_data import StockMetadata

    ticker = ticker.upper().strip()
    yf_symbol = _normalize_yf_symbol(ticker)
    candidate_tickers = list(
        dict.fromkeys([ticker, yf_symbol, ticker.split(".")[0]])
    )

    limitations = []

    income_data = income_periods[0][1] if income_periods else {}
    balance_data = balance_periods[0][1] if balance_periods else {}

    reporting_period = (
        income_periods[0][0]
        if income_periods
        else (
            balance_periods[0][0]
            if balance_periods
            else None
        )
    )

    if reporting_period:
        try:
            rep_dt = _dt.strptime(
                reporting_period[:10], "%Y-%m-%d"
            ).date()

            if (_date.today() - rep_dt).days > 450:
                limitations.append(
                    f"Latest financial statement period ({reporting_period}) "
                    "is over 15 months old and may be outdated."
                )

        except ValueError:
            pass

    if not has_meta and not company_name:
        limitations.append(
            f"No company metadata found for {ticker}. "
            "Run GET /stocks/{ticker} first to populate the database."
        )

    if not income_data:
        limitations.append(
            "No income statement found in DB or live feed."
        )

    if not balance_data:
        limitations.append(
            "No balance sheet found in DB or live feed."
        )

    # Financial statement field names
    rev_keys = (
        "Total Revenue",
        "Operating Revenue",
        "totalRevenue",
        "operatingRevenue",
        "Revenue",
        "Gross Revenue",
    )
    ni_keys = (
        "Net Income",
        "netIncome",
        "Net Income Common Stockholders",
        "Net Income From Continuing Operation Net Minority Interest",
    )

    revenue = _safe_get(income_data, *rev_keys)
    net_income = _safe_get(income_data, *ni_keys)

    total_assets = _safe_get(
        balance_data,
        "Total Assets",
        "totalAssets",
    )

    total_debt = _safe_get(
        balance_data,
        "Total Debt",
        "totalDebt",
        "Long Term Debt",
        "longTermDebt",
    )

    equity = _safe_get(
        balance_data,
        "Total Equity Gross Minority Interest",
        "Stockholders Equity",
        "totalStockholderEquity",
        "Total Stockholder Equity",
        "stockholdersEquity",
    )

    if pb_ratio is None and market_cap and equity and equity > 0:
        raw_pb = market_cap / equity

        if 0.1 <= raw_pb <= 108:
            pb_ratio = round(raw_pb, 4)
        else:
            limitations.append(
                "P/B ratio could not be calculated reliably — "
                "unit mismatch between market_cap and equity values."
            )

    request = FundamentalAnalysisRequest(
        ticker=ticker,
        company_name=company_name or ticker,
        revenue=revenue,
        net_income=net_income,
        total_assets=total_assets,
        total_debt=total_debt,
        shareholders_equity=equity,
        pe_ratio=pe_ratio,
        pb_ratio=pb_ratio,
    )

    response = fundamental_agent.analyze(request)

    response.reporting_period = reporting_period
    response.currency = currency
    response.data_source = data_source

    # Multi-period growth calculations
    if len(income_periods) >= 2:
        prev_period_date, prev_inc = income_periods[1]

        prev_rev = _safe_get(prev_inc, *rev_keys)
        prev_ni = _safe_get(prev_inc, *ni_keys)

        hist_parts = []

        if revenue is not None and prev_rev and prev_rev != 0:
            rev_growth = round(
                ((revenue - prev_rev) / abs(prev_rev)) * 100,
                2
            )

            response.revenue_growth_pct = rev_growth

            direction = "grew" if rev_growth >= 0 else "declined"

            hist_parts.append(
                f"Revenue {direction} by {abs(rev_growth)}% "
                f"compared to {prev_period_date}."
            )

        if net_income is not None and prev_ni and prev_ni != 0:
            ni_growth = round(
                ((net_income - prev_ni) / abs(prev_ni)) * 100,
                2
            )

            response.earnings_growth_pct = ni_growth

            direction = "increased" if ni_growth >= 0 else "decreased"

            hist_parts.append(
                f"Net income {direction} by {abs(ni_growth)}% "
                f"compared to {prev_period_date}."
            )

        if hist_parts:
            response.historical_comparison = " ".join(hist_parts)

    # Peer comparison
    if db is not None and sector:
        try:
            peers = (
                db.query(StockMetadata)
                .filter(
                    StockMetadata.sector == sector,
                    StockMetadata.ticker.notin_(candidate_tickers),
                )
                .limit(5)
                .all()
            )

            peer_pes = [
                float(p.pe_ratio)
                for p in peers
                if p.pe_ratio is not None
            ]

            if peer_pes and pe_ratio is not None:
                avg_peer_pe = round(
                    sum(peer_pes) / len(peer_pes), 2
                )

                peer_names = ", ".join(
                    p.ticker for p in peers[:3]
                )

                rel = "above" if pe_ratio > avg_peer_pe else "below"

                response.peer_comparison = (
                    f"Compared with {len(peer_pes)} {sector} peer(s) "
                    f"({peer_names}, avg P/E {avg_peer_pe}), "
                    f"{ticker}'s P/E ({round(pe_ratio, 2)}) "
                    f"trades {rel} the peer average."
                )

        except Exception:
            pass

    response.data_limitations.extend(limitations)

    return response


def run_fundamental_from_db(
    db,                 # sqlalchemy.orm.Session
    ticker: str,
    auto_fetch: bool = True,
) -> FundamentalAnalysisResponse:
    """
    Fully automatic DB-driven fundamental analysis
    with multi-period comparison, peer comparison,
    staleness detection, and optional live yfinance fallback.
    """

    from backend.app.models.market_data import StockMetadata
    from backend.app.services.supervisor_market_context import (
        resolve_ticker_and_market
    )
    from models import FinancialStatement

    _, yf_symbol, resolved_market = resolve_ticker_and_market(ticker)

    ticker = ticker.upper().strip()

    if resolved_market in {"NSE", "BSE"}:
        candidate_tickers = [yf_symbol]
    else:
        candidate_tickers = list(
            dict.fromkeys([
                ticker,
                yf_symbol,
                ticker.split(".")[0]
            ])
        )

    meta = None

    if db is not None:
        meta = (
            db.query(StockMetadata)
            .filter(
                StockMetadata.ticker.in_(candidate_tickers)
            )
            .first()
        )

    company_name = (
        meta.name if (meta and meta.name) else None
    )
    sector = meta.sector if meta else None
    currency = meta.currency if meta else None
    data_source = meta.data_source if meta else None

    pe_ratio = (
        float(meta.pe_ratio)
        if (meta and meta.pe_ratio)
        else None
    )

    market_cap = (
        float(meta.market_cap)
        if (meta and meta.market_cap)
        else None
    )

    pb_ratio = None

    income_rows = []
    balance_rows = []

    if db is not None:
        income_rows = (
            db.query(FinancialStatement)
            .filter(
                FinancialStatement.ticker_symbol.in_(candidate_tickers),
                FinancialStatement.statement_type == "INCOME_STATEMENT"
            )
            .order_by(
                FinancialStatement.period_ending.desc()
            )
            .limit(2)
            .all()
        )

        balance_rows = (
            db.query(FinancialStatement)
            .filter(
                FinancialStatement.ticker_symbol.in_(candidate_tickers),
                FinancialStatement.statement_type == "BALANCE_SHEET"
            )
            .order_by(
                FinancialStatement.period_ending.desc()
            )
            .limit(2)
            .all()
        )

    income_periods = [
        (str(r.period_ending), dict(r.statement_data))
        for r in income_rows
        if r.statement_data
    ]

    balance_periods = [
        (str(r.period_ending), dict(r.statement_data))
        for r in balance_rows
        if r.statement_data
    ]

    if income_rows:
        currency = currency or income_rows[0].currency
        data_source = data_source or income_rows[0].data_source

    # Optional Yahoo Finance fallback
    if auto_fetch and (
        not meta or not income_periods or not balance_periods
    ):
        try:
            import yfinance as yf

            t_obj = yf.Ticker(yf_symbol)
            info = t_obj.info or {}

            if (
                not info
                and resolved_market not in {"NSE", "BSE"}
                and yf_symbol != ticker
            ):
                t_obj = yf.Ticker(ticker)
                info = t_obj.info or {}

            company_name = (
                company_name
                or info.get("longName")
                or info.get("shortName")
            )

            sector = sector or info.get("sector")
            currency = currency or info.get("currency")

            if pe_ratio is None and info.get("trailingPE") is not None:
                pe_ratio = float(info["trailingPE"])

            if market_cap is None and info.get("marketCap") is not None:
                market_cap = float(info["marketCap"])

            if pb_ratio is None and info.get("priceToBook") is not None:
                pb_ratio = float(info["priceToBook"])

            if not income_periods:
                income_periods = _extract_yf_periods(
                    t_obj.financials,
                    max_periods=2
                )

                if income_periods:
                    data_source = data_source or "Yahoo Finance"

            if not balance_periods:
                balance_periods = _extract_yf_periods(
                    t_obj.balance_sheet,
                    max_periods=2
                )

                if balance_periods:
                    data_source = data_source or "Yahoo Finance"

        except Exception as exc:
            print(
                "[FUNDAMENTAL DEBUG] Yahoo Finance fallback error:",
                str(exc)
            )

    return run_fundamental_from_periods(
        db=db,
        ticker=ticker,
        company_name=company_name,
        sector=sector,
        currency=currency,
        data_source=data_source,
        pe_ratio=pe_ratio,
        pb_ratio=pb_ratio,
        market_cap=market_cap,
        income_periods=income_periods,
        balance_periods=balance_periods,
        has_meta=bool(meta),
    )
