import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

PERIOD_DAYS_MAP: Dict[str, int] = {
    "1mo": 30,
    "3mo": 90,
    "6mo": 180,
    "1y": 365,
    "2y": 730,
}

KNOWN_INDIAN_TICKERS = {"INFY", "TCS", "RELIANCE", "HDFCBANK", "TATAMOTORS", "WIPRO", "ICICIBANK"}


@dataclass
class SharedMarketContext:
    """Validated shared market identity, metadata, multi-period financials, and OHLCV prices."""

    requested_ticker: str
    bare_ticker: str
    yf_symbol: str
    market: str
    period: str
    company_name: str
    sector: Optional[str] = None
    industry: Optional[str] = None
    description: Optional[str] = None
    website: Optional[str] = None
    currency: Optional[str] = None
    data_source: Optional[str] = None
    pe_ratio: Optional[float] = None
    pb_ratio: Optional[float] = None
    market_cap: Optional[float] = None
    income_periods: List[Tuple[str, Dict[str, Any]]] = field(default_factory=list)
    balance_periods: List[Tuple[str, Dict[str, Any]]] = field(default_factory=list)
    historical_prices: List[Dict[str, Any]] = field(default_factory=list)
    data_sources: List[str] = field(default_factory=list)
    is_stale_data: bool = False
    staleness_warning: Optional[str] = None
    retrieved_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def resolve_ticker_and_market(ticker: str, market: str = "AUTO") -> Tuple[str, str, str]:
    """
    Standardizes ticker and exchange/market identification across NSE, BSE, and US markets.
    Rejects contradictory suffix + market combinations (F01).
    Returns (bare_ticker, yf_symbol, resolved_market).
    """
    clean = ticker.strip().upper()
    req_market = (market or "AUTO").strip().upper()

    if clean.endswith(".NS"):
        if req_market not in {"AUTO", "NSE"}:
            raise ValueError(f"Ticker suffix '.NS' conflicts with selected market '{req_market}'.")
        return clean[:-3], clean, "NSE"
    if clean.endswith((".BO", ".BSE")):
        if req_market not in {"AUTO", "BSE"}:
            raise ValueError(f"Ticker suffix conflicts with selected market '{req_market}'.")
        bare = clean.split(".")[0]
        return bare, f"{bare}.BO", "BSE"

    if req_market == "NSE":
        return clean, f"{clean}.NS", "NSE"
    if req_market == "BSE":
        return clean, f"{clean}.BO", "BSE"
    if req_market in {"NYSE", "NASDAQ"}:
        return clean, clean, req_market

    if clean in KNOWN_INDIAN_TICKERS:
        return clean, f"{clean}.NS", "NSE"
    return clean, clean, "US"


def filter_prices_by_period(
    records: List[Dict[str, Any]],
    period: str,
    reference_date: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """
    Filters OHLCV records to [cutoff_date, ref_date] relative to today's UTC date,
    rejecting stale and future-dated records (F02, R08), and sorts oldest -> newest.
    """
    if not records:
        return []

    days = PERIOD_DAYS_MAP.get(period, 180)
    ref_date = (reference_date or datetime.now(timezone.utc)).date()
    cutoff_date = ref_date - timedelta(days=days)

    parsed_dates: List[Tuple[datetime, Dict[str, Any]]] = []
    for rec in records:
        raw_date = str(rec.get("date") or "")[:10]
        try:
            dt = datetime.strptime(raw_date, "%Y-%m-%d")
            if cutoff_date <= dt.date() <= ref_date:
                parsed_dates.append((dt, rec))
        except ValueError:
            continue

    parsed_dates.sort(key=lambda pair: pair[0])
    return [rec for _, rec in parsed_dates]


def _extract_yf_periods(df: Any, max_periods: int = 2) -> List[Tuple[str, Dict[str, Any]]]:
    if df is None or getattr(df, "empty", True):
        return []
    periods: List[Tuple[str, Dict[str, Any]]] = []
    for col in list(df.columns)[:max_periods]:
        series = df[col].dropna()
        data = {str(k): float(v) for k, v in series.items() if v is not None}
        if data:
            periods.append((str(col)[:10], data))
    return periods


def fetch_shared_market_context(
    db: Any,
    ticker: str,
    market: str = "AUTO",
    period: str = "6mo",
    company_name: Optional[str] = None,
) -> SharedMarketContext:
    """
    Loads company metadata, multi-period financial statements, and fresh period-filtered
    OHLCV prices ONCE into shared state without cross-exchange mixing (F03, F04).
    """
    bare_ticker, yf_symbol, resolved_market = resolve_ticker_and_market(ticker, market)
    # Prevent cross-exchange mixing: for NSE/BSE use exact exchange-qualified symbol (F03)
    if resolved_market in {"NSE", "BSE"}:
        candidate_tickers = [yf_symbol]
    else:
        candidate_tickers = list(dict.fromkeys([ticker.strip().upper(), yf_symbol, bare_ticker]))

    resolved_name = company_name
    sector: Optional[str] = None
    industry: Optional[str] = None
    description: Optional[str] = None
    website: Optional[str] = None
    currency: Optional[str] = None
    primary_source: Optional[str] = None
    pe_ratio: Optional[float] = None
    pb_ratio: Optional[float] = None
    market_cap: Optional[float] = None
    income_periods: List[Tuple[str, Dict[str, Any]]] = []
    balance_periods: List[Tuple[str, Dict[str, Any]]] = []
    historical_prices: List[Dict[str, Any]] = []
    sources: List[str] = []

    if db is not None:
        try:
            from backend.app.models.market_data import HistoricalPrice, StockMetadata
            from models import Company, FinancialStatement

            meta = db.query(StockMetadata).filter(StockMetadata.ticker.in_(candidate_tickers)).first()
            if meta:
                resolved_name = resolved_name or meta.name
                sector = meta.sector
                industry = meta.industry
                currency = meta.currency
                primary_source = meta.data_source
                pe_ratio = float(meta.pe_ratio) if meta.pe_ratio is not None else None
                market_cap = float(meta.market_cap) if meta.market_cap is not None else None
                if meta.exchange:
                    resolved_market = meta.exchange
                sources.append(f"DB:{meta.data_source or 'StockMetadata'}")

            # Load company profile description & website from Module 2 companies table if available
            try:
                company_row = db.query(Company).filter(Company.ticker_symbol.in_(candidate_tickers)).first()
                if company_row:
                    resolved_name = resolved_name or company_row.company_name
                    sector = sector or company_row.sector
                    industry = industry or company_row.industry
                    description = company_row.description or None
                    website = company_row.website or None
                    currency = currency or company_row.currency
                    if market_cap is None and company_row.market_cap is not None:
                        market_cap = float(company_row.market_cap)
                    if company_row.exchange:
                        resolved_market = company_row.exchange
            except Exception:
                pass

            rows = (
                db.query(HistoricalPrice)
                .filter(HistoricalPrice.ticker.in_(candidate_tickers))
                .order_by(HistoricalPrice.date.asc())
                .all()
            )
            if rows:
                raw_db_prices = [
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
                historical_prices = filter_prices_by_period(raw_db_prices, period)
                if historical_prices:
                    sources.append("DB:HistoricalPrice")

            inc_rows = (
                db.query(FinancialStatement)
                .filter(
                    FinancialStatement.ticker_symbol.in_(candidate_tickers),
                    FinancialStatement.statement_type == "INCOME_STATEMENT",
                )
                .order_by(FinancialStatement.period_ending.desc())
                .limit(2)
                .all()
            )
            bal_rows = (
                db.query(FinancialStatement)
                .filter(
                    FinancialStatement.ticker_symbol.in_(candidate_tickers),
                    FinancialStatement.statement_type == "BALANCE_SHEET",
                )
                .order_by(FinancialStatement.period_ending.desc())
                .limit(2)
                .all()
            )
            income_periods = [(str(r.period_ending), dict(r.statement_data)) for r in inc_rows if r.statement_data]
            balance_periods = [(str(r.period_ending), dict(r.statement_data)) for r in bal_rows if r.statement_data]
            if inc_rows:
                currency = currency or inc_rows[0].currency
                primary_source = primary_source or inc_rows[0].data_source
        except Exception:
            logger.exception("Error loading shared market context from DB for %s", ticker)

    # Check price freshness against today's date (R08 / F04)
    prices_stale = False
    newest_date_str: Optional[str] = None
    if historical_prices:
        newest_date_str = str(historical_prices[-1]["date"])[:10]
        try:
            newest_dt = datetime.strptime(newest_date_str, "%Y-%m-%d").date()
            prices_stale = (datetime.now(timezone.utc).date() - newest_dt).days > 7
        except ValueError:
            prices_stale = True

    need_live_prices = len(historical_prices) < 20 or prices_stale
    need_live_info = (
        not resolved_name
        or not sector
        or not description
        or not income_periods
        or not balance_periods
    )
    live_refresh_failed = False

    if need_live_prices or need_live_info:
        try:
            import yfinance as yf

            t_obj = yf.Ticker(yf_symbol)
            if need_live_prices:
                hist_df = t_obj.history(period=period, timeout=10)
                # Do NOT fall back from NSE/BSE to US bare ticker to avoid cross-exchange mixing (F03)
                if hist_df.empty and resolved_market not in {"NSE", "BSE"} and yf_symbol != bare_ticker:
                    t_obj = yf.Ticker(bare_ticker)
                    hist_df = t_obj.history(period=period, timeout=10)
                if not hist_df.empty:
                    live_prices = [
                        {
                            "date": idx.strftime("%Y-%m-%d"),
                            "open": float(row["Open"]),
                            "high": float(row["High"]),
                            "low": float(row["Low"]),
                            "close": float(row["Close"]),
                            "volume": int(row["Volume"]),
                        }
                        for idx, row in hist_df.iterrows()
                    ]
                    historical_prices = filter_prices_by_period(live_prices, period)
                    sources.append("yfinance:OHLCV")
                    prices_stale = False
                elif prices_stale:
                    live_refresh_failed = True

            if need_live_info:
                info = t_obj.info or {}
                resolved_name = resolved_name or info.get("longName") or info.get("shortName")
                sector = sector or info.get("sector")
                industry = industry or info.get("industry")
                description = description or info.get("longBusinessSummary") or info.get("shortBusinessSummary")
                website = website or info.get("website")
                currency = currency or info.get("currency")
                if pe_ratio is None and info.get("trailingPE") is not None:
                    pe_ratio = float(info["trailingPE"])
                if pb_ratio is None and info.get("priceToBook") is not None:
                    pb_ratio = float(info["priceToBook"])
                if market_cap is None and info.get("marketCap") is not None:
                    market_cap = float(info["marketCap"])
                if not income_periods:
                    income_periods = _extract_yf_periods(t_obj.financials, max_periods=2)
                if not balance_periods:
                    balance_periods = _extract_yf_periods(t_obj.balance_sheet, max_periods=2)
                if info or income_periods or balance_periods:
                    primary_source = primary_source or "Yahoo Finance"
                    sources.append("yfinance:Fundamentals")
        except Exception as exc:
            if prices_stale:
                live_refresh_failed = True
            logger.warning("Shared live yfinance lookup failed for %s: %s", yf_symbol, exc)

    staleness_warning: Optional[str] = None
    if prices_stale and live_refresh_failed and historical_prices:
        staleness_warning = (
            f"Cached historical prices for {yf_symbol} are stale (latest date: {newest_date_str}); "
            "live market refresh failed."
        )

    return SharedMarketContext(
        requested_ticker=ticker.strip().upper(),
        bare_ticker=bare_ticker,
        yf_symbol=yf_symbol,
        market=resolved_market,
        period=period,
        company_name=resolved_name or bare_ticker,
        sector=sector,
        industry=industry,
        description=description,
        website=website,
        currency=currency,
        data_source=primary_source,
        pe_ratio=pe_ratio,
        pb_ratio=pb_ratio,
        market_cap=market_cap,
        income_periods=income_periods,
        balance_periods=balance_periods,
        historical_prices=historical_prices,
        data_sources=list(dict.fromkeys(sources)),
        is_stale_data=bool(staleness_warning),
        staleness_warning=staleness_warning,
    )
