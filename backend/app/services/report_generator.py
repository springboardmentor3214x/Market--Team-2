"""
Module 8 — AI-Powered Research Report Generator.

Combines validated outputs from all four specialized agents (Fundamental,
Technical, News & Sentiment, and Risk) received via the LangGraph Supervisor
into one structured, accurate, transparent ResearchReportDocument (Sections A–G).

Design principles:
  1. Zero fabricated numbers — all metrics and trend statistics are derived
     strictly from validated agent outputs and deterministic Python math.
  2. Transparent completeness — missing, skipped, failed, or outdated data
     is always disclosed in missing_sections and data_limitations.
  3. Balanced synthesis — conflicting signals across agents and internal news
     reports are preserved prominently and never smoothed over.
  4. Optional grounded LLM polishing — when an API key (GEMINI_API_KEY or
     OPENAI_API_KEY) is configured, narratives may be refined by the LLM,
     guarded by a numeric grounding check with clean fallback to deterministic
     synthesis.
"""

from __future__ import annotations

import json
import logging
import math
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.crud.crud_module3 import (
    get_all_agent_results_for_task,
    get_report_by_task,
    get_research_task,
    save_research_report,
)
from backend.app.models.research_models import (
    AgentStatus,
    ResearchReport,
    ResearchTask,
    SourceDocument,
)
from backend.app.schemas.report import (
    CompanyOverviewSection,
    ConflictingFindingsSection,
    FundamentalSection,
    NewsSection,
    ReportCorporateEvent,
    ReportNewsArticle,
    ReportSourceEntry,
    ResearchReportDocument,
    RiskSection,
    SectionStatus,
    SourcesAndLimitationsSection,
    TechnicalSection,
    TechnicalTrendSummary,
)
from backend.app.validators.agent_output_validator import validate_agent_output

logger = logging.getLogger(__name__)

AGENT_ORDER: Tuple[str, ...] = ("fundamental", "technical", "news", "risk")
AGENT_LABELS: Dict[str, str] = {
    "fundamental": "Fundamental Analysis",
    "technical": "Technical Analysis",
    "news": "News & Sentiment Analysis",
    "risk": "Risk Assessment",
}

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])[-+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?")
_SAFE_STANDARD_NUMBERS: Set[float] = {
    0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0,
    12.0, 14.0, 15.0, 20.0, 24.0, 26.0, 30.0, 50.0, 60.0, 70.0, 90.0, 100.0, 252.0,
}


def _dedupe_strings(items: Iterable[Any]) -> List[str]:
    seen: Set[str] = set()
    out: List[str] = []
    for item in items:
        text = str(item or "").strip()
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def _safe_float(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
        if math.isnan(num) or math.isinf(num):
            return None
        return num
    except (TypeError, ValueError):
        return None


def _safe_http_url(url: Any) -> Optional[str]:
    text = str(url or "").strip()
    if not text:
        return None
    try:
        parsed = urlparse(text)
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            return text
    except Exception:
        pass
    return None


def _fmt_num(value: Optional[float], decimals: int = 2) -> str:
    if value is None:
        return "N/A"
    return f"{value:,.{decimals}f}"


def _fmt_money(value: Optional[float], currency: Optional[str] = None) -> str:
    if value is None:
        return "N/A"
    abs_val = abs(value)
    if abs_val >= 1e12:
        scaled = f"{value / 1e12:,.2f}T"
    elif abs_val >= 1e9:
        scaled = f"{value / 1e9:,.2f}B"
    elif abs_val >= 1e6:
        scaled = f"{value / 1e6:,.2f}M"
    else:
        scaled = f"{value:,.2f}"
    prefix = f"{currency} " if currency else ""
    return f"{prefix}{scaled}"


def _format_iso_utc(dt_value: Any) -> Optional[str]:
    if dt_value is None:
        return None
    if isinstance(dt_value, str):
        return dt_value.strip() or None
    if isinstance(dt_value, datetime):
        if dt_value.tzinfo is None:
            dt_value = dt_value.replace(tzinfo=timezone.utc)
        return dt_value.astimezone(timezone.utc).isoformat()
    return str(dt_value)


def _compute_trend_summary(tech_data: Dict[str, Any]) -> Optional[TechnicalTrendSummary]:
    """Computes deterministic period trend statistics strictly from technical series."""
    series = tech_data.get("series") or []
    valid_points = [
        p for p in series
        if isinstance(p, dict) and _safe_float(p.get("close")) is not None
    ]

    sma_val = _safe_float(tech_data.get("sma"))
    ema_val = _safe_float(tech_data.get("ema"))
    rsi_val = _safe_float(tech_data.get("rsi"))
    macd_val = _safe_float(tech_data.get("macd"))
    macd_sig = _safe_float(tech_data.get("macd_signal"))

    rsi_zone: Optional[str] = None
    if rsi_val is not None:
        if rsi_val > 70:
            rsi_zone = "overbought (>70)"
        elif rsi_val < 30:
            rsi_zone = "oversold (<30)"
        else:
            rsi_zone = "neutral (30–70)"

    macd_relation: Optional[str] = None
    if macd_val is not None and macd_sig is not None:
        if macd_val > macd_sig:
            macd_relation = "MACD above signal line"
        elif macd_val < macd_sig:
            macd_relation = "MACD below signal line"
        else:
            macd_relation = "MACD equal to signal line"

    if not valid_points:
        if rsi_zone or macd_relation:
            return TechnicalTrendSummary(
                trading_days=0,
                rsi_zone=rsi_zone,
                macd_relation=macd_relation,
            )
        return None

    first = valid_points[0]
    last = valid_points[-1]
    start_close = _safe_float(first.get("close"))
    end_close = _safe_float(last.get("close"))

    change_abs = (
        round(end_close - start_close, 2)
        if start_close is not None and end_close is not None
        else None
    )
    change_pct = (
        round(((end_close - start_close) / start_close) * 100.0, 2)
        if start_close is not None and end_close is not None and start_close > 0
        else None
    )

    highs = [h for h in (_safe_float(p.get("high")) for p in valid_points) if h is not None]
    lows = [l for l in (_safe_float(p.get("low")) for p in valid_points) if l is not None]
    closes = [c for c in (_safe_float(p.get("close")) for p in valid_points) if c is not None]
    volumes = [v for v in (_safe_float(p.get("volume")) for p in valid_points) if v is not None]

    price_vs_sma: Optional[str] = None
    if end_close is not None and sma_val is not None:
        price_vs_sma = "above SMA" if end_close > sma_val else ("below SMA" if end_close < sma_val else "at SMA")

    price_vs_ema: Optional[str] = None
    if end_close is not None and ema_val is not None:
        price_vs_ema = "above EMA" if end_close > ema_val else ("below EMA" if end_close < ema_val else "at EMA")

    return TechnicalTrendSummary(
        start_date=str(first.get("date") or "")[:10] or None,
        end_date=str(last.get("date") or "")[:10] or None,
        start_close=round(start_close, 2) if start_close is not None else None,
        end_close=round(end_close, 2) if end_close is not None else None,
        period_change_abs=change_abs,
        period_change_pct=change_pct,
        period_high=round(max(highs or closes), 2) if (highs or closes) else None,
        period_low=round(min(lows or closes), 2) if (lows or closes) else None,
        avg_volume=round(sum(volumes) / len(volumes), 0) if volumes else None,
        trading_days=len(valid_points),
        price_vs_sma=price_vs_sma,
        price_vs_ema=price_vs_ema,
        rsi_zone=rsi_zone,
        macd_relation=macd_relation,
    )


def _agent_section_status(
    agent_name: str,
    data: Optional[Dict[str, Any]],
    agent_statuses: Dict[str, Dict[str, Any]],
) -> SectionStatus:
    info = agent_statuses.get(agent_name) or {}
    raw_status = str(info.get("status") or "").lower()
    if data and isinstance(data, dict):
        return "available"
    if raw_status == "skipped":
        return "skipped"
    if raw_status == "failed":
        return "failed"
    return "unavailable"


def _build_fundamental_narrative(sec: FundamentalSection, company_label: str) -> str:
    if not sec.available:
        reason = {
            "skipped": "was skipped in this selective research run",
            "failed": "could not be completed due to missing or invalid source data",
        }.get(sec.status, "is unavailable")
        return f"Fundamental analysis for {company_label} {reason}. No financial figures were assumed or generated."

    parts: List[str] = []
    if sec.signal:
        parts.append(f"Overall rule-based fundamental assessment for {company_label} is {sec.signal}.")
    if sec.revenue is not None or sec.net_income is not None:
        rev_str = _fmt_money(sec.revenue, sec.currency)
        ni_str = _fmt_money(sec.net_income, sec.currency)
        period_note = f" for reporting period {sec.reporting_period}" if sec.reporting_period else ""
        parts.append(f"Reported revenue is {rev_str} with net income of {ni_str}{period_note}.")
    if sec.revenue_growth_pct is not None:
        verb = "increased" if sec.revenue_growth_pct >= 0 else "declined"
        parts.append(f"Revenue {verb} by {abs(sec.revenue_growth_pct):.2f}% versus the prior period.")
    if sec.earnings_growth_pct is not None:
        verb = "increased" if sec.earnings_growth_pct >= 0 else "decreased"
        parts.append(f"Net income {verb} by {abs(sec.earnings_growth_pct):.2f}% versus the prior period.")
    if sec.profitability_summary:
        parts.append(sec.profitability_summary)
    if sec.financial_stability:
        parts.append(sec.financial_stability)

    valuation_bits: List[str] = []
    if sec.pe_ratio is not None:
        valuation_bits.append(f"P/E ratio of {_fmt_num(sec.pe_ratio)}")
    if sec.pb_ratio is not None:
        valuation_bits.append(f"P/B ratio of {_fmt_num(sec.pb_ratio)}")
    if valuation_bits:
        parts.append(f"Current valuation ratios reflect a {' and '.join(valuation_bits)}.")
    if sec.peer_comparison:
        parts.append(sec.peer_comparison)
    return " ".join(parts)


def _build_technical_narrative(sec: TechnicalSection, company_label: str, period: str) -> str:
    if not sec.available:
        reason = {
            "skipped": "was skipped in this selective research run",
            "failed": "could not be completed due to insufficient or invalid historical price data",
        }.get(sec.status, "is unavailable")
        return f"Technical analysis for {company_label} {reason}. No price trends or indicator values were generated."

    parts: List[str] = []
    sig_label = (sec.signal or "neutral").replace("_", " ").upper()
    parts.append(f"Over the {period} analysis window, the historical technical condition for {company_label} is {sig_label}.")
    ts = sec.trend_summary
    if ts and ts.start_close is not None and ts.end_close is not None and ts.period_change_pct is not None:
        direction = "gained" if ts.period_change_pct >= 0 else "declined"
        parts.append(
            f"From {ts.start_date or 'period start'} ({_fmt_num(ts.start_close)}) to "
            f"{ts.end_date or 'period end'} ({_fmt_num(ts.end_close)}), the stock {direction} "
            f"{abs(ts.period_change_pct):.2f}% across {ts.trading_days} trading day(s), "
            f"ranging between {_fmt_num(ts.period_low)} and {_fmt_num(ts.period_high)}."
        )
    if sec.explanation:
        parts.append(sec.explanation)
    if sec.historical_volatility is not None:
        parts.append(f"20-day rolling annualized historical volatility stands at {sec.historical_volatility:.2f}%.")
    return " ".join(parts)


def _build_news_narrative(sec: NewsSection, company_label: str) -> str:
    if not sec.available:
        reason = {
            "skipped": "was skipped in this selective research run",
            "failed": "could not be retrieved or contained insufficient articles",
        }.get(sec.status, "is unavailable")
        return f"News and sentiment coverage for {company_label} {reason}. No headlines or announcements were fabricated."

    parts: List[str] = []
    sent_label = (sec.overall_sentiment or "neutral").replace("_", " ").upper()
    score_txt = f" (normalized score {sec.sentiment_score:+.2f})" if sec.sentiment_score is not None else ""
    parts.append(
        f"Across {sec.total_articles} retrieved item(s) "
        f"({sec.official_announcements_count} official announcement(s), {sec.news_reports_count} news report(s)), "
        f"overall sentiment for {company_label} is {sent_label}{score_txt}: "
        f"{sec.positive_count} positive, {sec.negative_count} negative, and {sec.neutral_count} neutral."
    )
    if sec.summary:
        parts.append(sec.summary)
    if sec.conflicting_reports:
        parts.append(
            f"The News & Sentiment Agent flagged {len(sec.conflicting_reports)} conflicting or unconfirmed report(s) requiring careful review."
        )
    return " ".join(parts)


def _build_risk_narrative(sec: RiskSection, company_label: str) -> str:
    if not sec.available:
        reason = {
            "skipped": "was skipped in this selective research run",
            "failed": "could not be completed due to missing numerical risk inputs",
        }.get(sec.status, "is unavailable")
        return f"Risk assessment for {company_label} {reason}."

    parts: List[str] = []
    if sec.explanation:
        parts.append(sec.explanation)
    if sec.financial_risks:
        parts.append(f"{len(sec.financial_risks)} financial risk factor(s) were flagged from balance-sheet and income metrics.")
    if sec.sector_risks:
        parts.append(f"{len(sec.sector_risks)} industry/sector risk factor(s) apply to {company_label}'s operating domain.")
    if sec.agent_conflicts:
        parts.append(f"{len(sec.agent_conflicts)} cross-agent conflict(s) heighten analytical uncertainty.")
    return " ".join(parts)


def _build_conflict_explanation(
    cross_conflicts: List[str],
    news_conflicts: List[str],
    unavailable_agents: List[str],
) -> str:
    total = len(cross_conflicts) + len(news_conflicts)
    if total > 0:
        parts = [
            f"{total} conflicting or divergent finding(s) were identified "
            f"({len(cross_conflicts)} cross-agent, {len(news_conflicts)} news-internal). "
            "Both positive and negative signals are preserved below so users can evaluate "
            "uncertainty rather than relying on a single-sided conclusion."
        ]
        if unavailable_agents:
            parts.append(
                f"Note: {', '.join(a.capitalize() for a in unavailable_agents)} "
                "could not be included in cross-checks because output was unavailable or skipped."
            )
        return " ".join(parts)
    if unavailable_agents:
        return (
            "No conflicting findings were detected among the available agents. "
            f"However, cross-checking is incomplete because {', '.join(a.capitalize() for a in unavailable_agents)} "
            "did not provide completed outputs."
        )
    return (
        "No material conflicts were detected across the Fundamental, Technical, News & Sentiment, "
        "and Risk Analysis agents for this analysis period. This does not eliminate market risk or uncertainty."
    )


def _build_executive_summary(
    overview: CompanyOverviewSection,
    fund: FundamentalSection,
    tech: TechnicalSection,
    news: NewsSection,
    risk: RiskSection,
    conflicts: ConflictingFindingsSection,
    missing_sections: List[str],
) -> str:
    parts: List[str] = [
        f"This research report consolidates multi-agent analysis for {overview.company_name} "
        f"({overview.ticker}, {overview.market}) over the {overview.analysis_period} analysis period."
    ]
    snapshot_bits: List[str] = []
    if fund.available and fund.signal:
        snapshot_bits.append(f"Fundamental signal: {fund.signal}")
    if tech.available and tech.signal:
        snapshot_bits.append(f"Technical condition: {tech.signal.upper()}")
    if news.available and news.overall_sentiment:
        snapshot_bits.append(f"News sentiment: {news.overall_sentiment.upper()}")
    if risk.available and risk.risk_level:
        snapshot_bits.append(f"Risk level: {risk.risk_level.replace('_', ' ').upper()}")
    if snapshot_bits:
        parts.append("Key validated signals — " + "; ".join(snapshot_bits) + ".")
    if conflicts.has_conflicts:
        parts.append(
            f"Conflicting findings detected ({conflicts.total_conflicts}): review Section F for divergent signals across agents or news sources."
        )
    if missing_sections:
        parts.append(
            f"Report coverage notice: {len(missing_sections)} section(s) or data item(s) are incomplete or unavailable; see Section G."
        )
    return " ".join(parts)


def _extract_allowed_numbers(text: str) -> Set[float]:
    allowed: Set[float] = set(_SAFE_STANDARD_NUMBERS)
    for raw in _NUMBER_RE.findall(text):
        cleaned = raw.replace(",", "")
        try:
            val = float(cleaned)
            allowed.add(round(abs(val), 2))
            allowed.add(round(abs(val), 1))
            allowed.add(round(abs(val), 0))
        except ValueError:
            continue
    return allowed


def _is_text_numerically_grounded(candidate: str, allowed_numbers: Set[float]) -> bool:
    """Rejects LLM-generated prose that introduces numbers absent from validated data."""
    for raw in _NUMBER_RE.findall(candidate):
        cleaned = raw.replace(",", "")
        try:
            val = abs(float(cleaned))
        except ValueError:
            continue
        if val in _SAFE_STANDARD_NUMBERS:
            continue
        # Years like 2020-2035 are allowed if present in context or typical ISO dates
        if 1990 <= val <= 2035 and val.is_integer():
            if round(val, 0) not in allowed_numbers:
                return False
            continue
        matched = any(
            abs(val - ref) <= max(0.05, 0.005 * ref)
            for ref in allowed_numbers
        )
        if not matched:
            logger.warning("LLM grounding guard rejected ungrounded number '%s'", raw)
            return False
    return True


def _try_llm_polish_narratives(
    doc: ResearchReportDocument,
) -> Tuple[Optional[Dict[str, str]], str]:
    """
    Optional grounded LLM narrative synthesis.
    Activates ONLY when GEMINI_API_KEY or OPENAI_API_KEY is configured in environment.
    Never invents numbers: output is verified against all numbers present in validated sections.
    """
    gemini_key = settings.GEMINI_API_KEY
    openai_key = settings.OPENAI_API_KEY
    preferred = settings.REPORT_LLM_PROVIDER

    provider = ""
    if preferred == "gemini" and gemini_key:
        provider = "gemini"
    elif preferred == "openai" and openai_key:
        provider = "openai"
    elif gemini_key:
        provider = "gemini"
    elif openai_key:
        provider = "openai"
    else:
        return None, "deterministic"

    # Build compact validated facts payload (excluding full price series for token efficiency)
    facts_payload = {
        "company_overview": doc.company_overview.model_dump(),
        "fundamental_analysis": doc.fundamental_analysis.model_dump(exclude={"narrative"}),
        "technical_analysis": doc.technical_analysis.model_dump(exclude={"series", "narrative"}),
        "news_and_sentiment": doc.news_and_sentiment.model_dump(exclude={"narrative", "articles"}),
        "recent_headlines": [
            {"headline": a.headline, "source": a.source, "published_at": a.published_at, "sentiment": a.sentiment}
            for a in doc.news_and_sentiment.articles[:8]
        ],
        "risk_assessment": doc.risk_assessment.model_dump(exclude={"narrative"}),
        "conflicting_findings": doc.conflicting_findings.model_dump(),
        "missing_sections": doc.sources_and_limitations.missing_sections,
    }
    facts_json = json.dumps(facts_payload, default=str)
    allowed_numbers = _extract_allowed_numbers(facts_json)

    system_prompt = (
        "You are a factual equity research report editor. Rewrite concise, clear, neutral, "
        "plain-English explanations for each section using ONLY the facts and numbers provided "
        "in the JSON payload. Strict rules: "
        "(1) Do NOT invent, estimate, or alter any number, percentage, date, URL, or news event. "
        "(2) Do NOT hide negative findings or conflicting signals. "
        "(3) Do NOT give buy/sell recommendations or price predictions. "
        "(4) Return ONLY valid JSON with keys: executive_summary, fundamental_narrative, "
        "technical_narrative, news_narrative, risk_narrative, conflict_narrative."
    )
    user_prompt = f"Validated research data:\n{facts_json}"

    raw_text = ""
    model_used = ""
    try:
        if provider == "gemini":
            model_used = settings.REPORT_LLM_MODEL or "gemini-2.0-flash"
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model_used}:generateContent?key={gemini_key}"
            )
            payload = {
                "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            }
            resp = httpx.post(url, json=payload, timeout=20.0)
            resp.raise_for_status()
            data = resp.json()
            raw_text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
            )
        else:
            model_used = settings.REPORT_LLM_MODEL or "gpt-4o-mini"
            url = "https://api.openai.com/v1/chat/completions"
            headers = {"Authorization": f"Bearer {openai_key}"}
            payload = {
                "model": model_used,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            resp = httpx.post(url, headers=headers, json=payload, timeout=20.0)
            resp.raise_for_status()
            data = resp.json()
            raw_text = data["choices"][0]["message"]["content"]

        parsed = json.loads(raw_text)
        expected_keys = (
            "executive_summary",
            "fundamental_narrative",
            "technical_narrative",
            "news_narrative",
            "risk_narrative",
            "conflict_narrative",
        )
        if not isinstance(parsed, dict) or not all(
            isinstance(parsed.get(k), str) and parsed[k].strip() for k in expected_keys
        ):
            logger.warning("LLM response missing required narrative keys; using deterministic output.")
            return None, "deterministic"

        for k in expected_keys:
            if not _is_text_numerically_grounded(parsed[k], allowed_numbers):
                logger.warning("LLM narrative key '%s' failed grounding check; falling back.", k)
                return None, "deterministic"

        return {k: parsed[k].strip() for k in expected_keys}, f"{provider}:{model_used}"
    except Exception as exc:
        logger.warning("Optional LLM narrative synthesis failed (%s); using deterministic output.", exc)
        return None, "deterministic"


def _build_sources_list(
    raw_data_sources: List[str],
    news_articles: List[ReportNewsArticle],
    db_source_docs: Optional[List[SourceDocument]],
    retrieved_at: Optional[str],
    fundamental_source: Optional[str],
    technical_available: bool,
) -> List[ReportSourceEntry]:
    entries: List[ReportSourceEntry] = []
    seen_keys: Set[Tuple[str, str]] = set()

    def _add(entry: ReportSourceEntry) -> None:
        key = (
            (entry.url or "").lower().strip(),
            (entry.title or entry.source_name).lower().strip(),
        )
        if key in seen_keys:
            return
        seen_keys.add(key)
        entries.append(entry)

    # Market & fundamental feeds
    for src in _dedupe_strings(raw_data_sources):
        _add(
            ReportSourceEntry(
                source_name=src,
                source_type="market_data_feed",
                title=f"Market & profile feed ({src})",
                url=None,
                published_at=None,
                retrieved_at=retrieved_at,
            )
        )
    if fundamental_source:
        _add(
            ReportSourceEntry(
                source_name=fundamental_source,
                source_type="financial_statements",
                title=f"Financial statements ({fundamental_source})",
                url=None,
                published_at=None,
                retrieved_at=retrieved_at,
            )
        )
    if technical_available:
        _add(
            ReportSourceEntry(
                source_name="OHLCV Technical Indicator Engine",
                source_type="calculated_metrics",
                title="Computed SMA, EMA, RSI, MACD & Historical Volatility",
                url=None,
                published_at=None,
                retrieved_at=retrieved_at,
            )
        )

    # News articles & official announcements
    for art in news_articles:
        _add(
            ReportSourceEntry(
                source_name=art.source,
                source_type=art.source_type,
                title=art.headline,
                url=_safe_http_url(art.url),
                published_at=art.published_at,
                retrieved_at=retrieved_at,
            )
        )

    # Persisted SourceDocument rows from DB (covers legacy records cleanly)
    for doc in db_source_docs or []:
        src_type = doc.source_type.value if hasattr(doc.source_type, "value") else str(doc.source_type)
        _add(
            ReportSourceEntry(
                source_name=src_type.replace("_", " ").title(),
                source_type=src_type.lower(),
                title=doc.title or doc.source_url,
                url=_safe_http_url(doc.source_url),
                published_at=_format_iso_utc(doc.published_at),
                retrieved_at=_format_iso_utc(doc.retrieved_at) or retrieved_at,
            )
        )

    return entries


def _lookup_company_profile_from_db(db: Optional[Session], ticker: str) -> Dict[str, Any]:
    if db is None or not ticker:
        return {}
    clean = ticker.strip().upper()
    bare = clean.split(".")[0]
    candidates = list(dict.fromkeys([clean, f"{bare}.NS", f"{bare}.BO", bare]))
    profile: Dict[str, Any] = {}
    try:
        from models import Company
        company = db.query(Company).filter(Company.ticker_symbol.in_(candidates)).first()
        if company:
            profile.update({
                "company_name": company.company_name,
                "exchange": company.exchange,
                "currency": company.currency,
                "sector": company.sector,
                "industry": company.industry,
                "description": company.description,
                "website": company.website,
                "market_cap": float(company.market_cap) if company.market_cap is not None else None,
            })
    except Exception:
        pass
    try:
        from backend.app.models.market_data import StockMetadata
        meta = db.query(StockMetadata).filter(StockMetadata.ticker.in_(candidates)).first()
        if meta:
            profile.setdefault("company_name", meta.name)
            profile.setdefault("exchange", meta.exchange)
            profile.setdefault("currency", meta.currency)
            profile.setdefault("sector", meta.sector)
            profile.setdefault("industry", meta.industry)
            if profile.get("market_cap") is None and meta.market_cap is not None:
                profile["market_cap"] = float(meta.market_cap)
    except Exception:
        pass
    return {k: v for k, v in profile.items() if v is not None and v != ""}


def build_report_document(
    payload: Dict[str, Any],
    *,
    report_id: Optional[str] = None,
    task_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    agent_statuses: Optional[Dict[str, Dict[str, Any]]] = None,
    db_source_docs: Optional[List[SourceDocument]] = None,
    db: Optional[Session] = None,
    use_llm: bool = False,
) -> ResearchReportDocument:
    """
    Builds a complete structured Module 8 ResearchReportDocument from a Supervisor
    handoff payload or final_report dict.
    """
    generated_at = datetime.now(timezone.utc).isoformat()
    meta = dict(metadata or payload.get("metadata") or {})
    statuses = dict(agent_statuses or payload.get("agent_statuses") or {})
    # Normalize legacy uppercase agent_status dict if agent_statuses wasn't provided
    if not statuses and isinstance(payload.get("agent_status"), dict):
        for name, st in payload["agent_status"].items():
            statuses[name] = {"agent": name, "status": str(st).lower(), "attempts": 0}

    agents_map = payload.get("agents") if isinstance(payload.get("agents"), dict) else {}
    fund_raw = payload.get("fundamental") if payload.get("fundamental") is not None else agents_map.get("fundamental")
    tech_raw = payload.get("technical") if payload.get("technical") is not None else agents_map.get("technical")
    news_raw = payload.get("news") if payload.get("news") is not None else agents_map.get("news")
    risk_raw = payload.get("risk") if payload.get("risk") is not None else agents_map.get("risk")

    ticker = str(payload.get("ticker") or payload.get("ticker_symbol") or meta.get("ticker") or "").strip().upper()
    market = str(payload.get("market") or meta.get("market") or "AUTO").strip().upper()
    period = str(payload.get("period") or payload.get("requested_period") or "6mo").strip()

    # Optional enrichment from Module 2 DB tables for missing profile description/website/sector
    db_profile = _lookup_company_profile_from_db(db, ticker) if (not meta.get("description") or not meta.get("sector")) else {}

    company_name = (
        payload.get("company_name")
        or meta.get("company_name")
        or (fund_raw or {}).get("company_name")
        or (news_raw or {}).get("company_name")
        or (risk_raw or {}).get("company_name")
        or db_profile.get("company_name")
        or ticker
    )
    sector = meta.get("sector") or db_profile.get("sector")
    industry = meta.get("industry") or db_profile.get("industry")
    description = meta.get("description") or db_profile.get("description")
    website = _safe_http_url(meta.get("website") or db_profile.get("website"))
    exchange = meta.get("exchange") or db_profile.get("exchange") or (market if market != "AUTO" else None)
    currency = meta.get("currency") or (fund_raw or {}).get("currency") or db_profile.get("currency")
    market_cap = _safe_float(meta.get("market_cap"))
    if market_cap is None:
        market_cap = _safe_float(db_profile.get("market_cap"))
    retrieved_at = payload.get("retrieved_at") or meta.get("retrieved_at")

    # Validate each supplied agent output lightly for numeric/schema sanity without dropping valid data
    def _clean_agent(agent_name: str, raw: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(raw, dict) or not raw:
            return None
        checked = validate_agent_output(agent_name, raw, expected_ticker=ticker or None, strict_semantic=False)
        if checked.data is not None:
            return checked.data
        return raw

    fund_data = _clean_agent("fundamental", fund_raw)
    tech_data = _clean_agent("technical", tech_raw)
    news_data = _clean_agent("news", news_raw)
    risk_data = _clean_agent("risk", risk_raw)

    # ── Section B: Fundamental Analysis ───────────────────────────────────────
    fund_status = _agent_section_status("fundamental", fund_data, statuses)
    if fund_data:
        fund_section = FundamentalSection(
            available=True,
            status="available",
            signal=fund_data.get("signal"),
            revenue=_safe_float(fund_data.get("revenue")),
            net_income=_safe_float(fund_data.get("net_income")),
            total_assets=_safe_float(fund_data.get("total_assets")),
            total_debt=_safe_float(fund_data.get("total_debt")),
            shareholders_equity=_safe_float(fund_data.get("shareholders_equity")),
            pe_ratio=_safe_float(fund_data.get("pe_ratio")),
            pb_ratio=_safe_float(fund_data.get("pb_ratio")),
            roe=_safe_float(fund_data.get("roe")),
            net_margin_pct=_safe_float(fund_data.get("net_margin_pct")),
            debt_to_assets=_safe_float(fund_data.get("debt_to_assets")),
            debt_to_equity=_safe_float(fund_data.get("debt_to_equity")),
            asset_turnover=_safe_float(fund_data.get("asset_turnover")),
            revenue_growth_pct=_safe_float(fund_data.get("revenue_growth_pct")),
            earnings_growth_pct=_safe_float(fund_data.get("earnings_growth_pct")),
            reporting_period=fund_data.get("reporting_period"),
            currency=fund_data.get("currency") or currency,
            data_source=fund_data.get("data_source") or meta.get("data_source"),
            profitability_summary=fund_data.get("profitability_summary"),
            financial_stability=fund_data.get("financial_stability"),
            historical_comparison=fund_data.get("historical_comparison"),
            peer_comparison=fund_data.get("peer_comparison"),
            threshold_basis=fund_data.get("threshold_basis"),
            warnings=_dedupe_strings(fund_data.get("warnings") or []),
            data_limitations=_dedupe_strings(fund_data.get("data_limitations") or []),
        )
    else:
        fund_section = FundamentalSection(available=False, status=fund_status)
    fund_section.narrative = _build_fundamental_narrative(fund_section, company_name)

    # ── Section C: Technical Analysis ─────────────────────────────────────────
    tech_status = _agent_section_status("technical", tech_data, statuses)
    trend_summary: Optional[TechnicalTrendSummary] = None
    if tech_data:
        trend_summary = _compute_trend_summary(tech_data)
        tech_section = TechnicalSection(
            available=True,
            status="available",
            signal=tech_data.get("signal"),
            sma=_safe_float(tech_data.get("sma")),
            sma_5=_safe_float(tech_data.get("sma_5")),
            sma_50=_safe_float(tech_data.get("sma_50")),
            ema=_safe_float(tech_data.get("ema")),
            rsi=_safe_float(tech_data.get("rsi")),
            macd=_safe_float(tech_data.get("macd")),
            macd_signal=_safe_float(tech_data.get("macd_signal")),
            macd_histogram=_safe_float(tech_data.get("macd_histogram")),
            historical_volatility=_safe_float(tech_data.get("historical_volatility")),
            trend_summary=trend_summary,
            series=list(tech_data.get("series") or []),
            explanation=tech_data.get("explanation"),
            methodology=tech_data.get("methodology"),
            warnings=_dedupe_strings(tech_data.get("warnings") or []),
            data_limitations=_dedupe_strings(tech_data.get("data_limitations") or []),
        )
    else:
        tech_section = TechnicalSection(available=False, status=tech_status)
    tech_section.narrative = _build_technical_narrative(tech_section, company_name, period)

    # ── Section A: Company Overview ───────────────────────────────────────────
    overview_missing = not (sector and industry and description)
    overview_status: SectionStatus = "partial" if overview_missing else "available"
    company_overview = CompanyOverviewSection(
        status=overview_status,
        company_name=str(company_name),
        ticker=ticker,
        yf_symbol=meta.get("yf_symbol"),
        exchange=exchange,
        market=market,
        sector=sector,
        industry=industry,
        description=description,
        website=website,
        currency=currency,
        market_cap=market_cap,
        report_generated_at=generated_at,
        analysis_period=period,
        price_date_start=trend_summary.start_date if trend_summary else None,
        price_date_end=trend_summary.end_date if trend_summary else None,
        trading_days_count=trend_summary.trading_days if trend_summary else None,
    )

    # ── Section D: News & Sentiment Summary ───────────────────────────────────
    news_status = _agent_section_status("news", news_data, statuses)
    parsed_articles: List[ReportNewsArticle] = []
    parsed_events: List[ReportCorporateEvent] = []
    if news_data:
        for art in news_data.get("articles") or []:
            if not isinstance(art, dict) or not art.get("headline"):
                continue
            parsed_articles.append(
                ReportNewsArticle(
                    headline=str(art.get("headline")),
                    source=str(art.get("source") or "Unknown Source"),
                    published_at=str(art.get("published_at") or "Date unavailable"),
                    url=_safe_http_url(art.get("url")),
                    source_type=str(art.get("source_type") or "news_report"),
                    is_official=bool(art.get("is_official", False)),
                    sentiment=art.get("sentiment"),
                    sentiment_score=_safe_float(art.get("sentiment_score")),
                    sentiment_reason=art.get("sentiment_reason"),
                    category=art.get("category"),
                    summary=art.get("summary") or art.get("description"),
                )
            )
        for ev in news_data.get("corporate_events") or []:
            if not isinstance(ev, dict) or not ev.get("headline"):
                continue
            parsed_events.append(
                ReportCorporateEvent(
                    event_type=str(ev.get("event_type") or "Corporate Update"),
                    headline=str(ev.get("headline")),
                    source=str(ev.get("source") or "Unknown Source"),
                    source_type=str(ev.get("source_type") or "news_report"),
                    is_official=bool(ev.get("is_official", False)),
                    published_at=str(ev.get("published_at") or "Date unavailable"),
                    url=_safe_http_url(ev.get("url")),
                    summary=ev.get("summary"),
                    relevance_explanation=ev.get("relevance_explanation"),
                    sentiment=str(ev.get("sentiment") or "neutral"),
                    importance=str(ev.get("importance") or "medium"),
                )
            )
        news_section = NewsSection(
            available=True,
            status="available",
            overall_sentiment=news_data.get("overall_sentiment"),
            sentiment_score=_safe_float(news_data.get("sentiment_score")),
            total_articles=int(news_data.get("total_articles") or len(parsed_articles)),
            positive_count=int(news_data.get("positive_count") or 0),
            negative_count=int(news_data.get("negative_count") or 0),
            neutral_count=int(news_data.get("neutral_count") or 0),
            official_announcements_count=int(news_data.get("official_announcements_count") or 0),
            news_reports_count=int(news_data.get("news_reports_count") or 0),
            key_events=_dedupe_strings(news_data.get("key_events") or []),
            articles=parsed_articles,
            corporate_events=parsed_events,
            conflicting_reports=_dedupe_strings(news_data.get("conflicting_reports") or []),
            conflict_details=list(news_data.get("conflict_details") or []),
            summary=news_data.get("summary"),
            disclaimer=news_data.get("disclaimer") or NewsSection().disclaimer,
            warnings=_dedupe_strings(news_data.get("warnings") or []),
            data_limitations=_dedupe_strings(news_data.get("data_limitations") or []),
        )
    else:
        news_section = NewsSection(available=False, status=news_status)
    news_section.narrative = _build_news_narrative(news_section, company_name)

    # ── Section E: Risk Assessment ────────────────────────────────────────────
    risk_status = _agent_section_status("risk", risk_data, statuses)
    if risk_data:
        max_dd = _safe_float(risk_data.get("maximum_drawdown"))
        max_dd_pct = _safe_float(risk_data.get("maximum_drawdown_pct"))
        if max_dd_pct is None and max_dd is not None:
            max_dd_pct = round(max_dd * 100.0, 2)
        risk_section = RiskSection(
            available=True,
            status="available",
            risk_level=risk_data.get("risk_level"),
            historical_volatility=_safe_float(risk_data.get("historical_volatility")),
            maximum_drawdown=max_dd,
            maximum_drawdown_pct=max_dd_pct,
            volatility_period=risk_data.get("volatility_period"),
            observations_count=risk_data.get("observations_count"),
            financial_risks=_dedupe_strings(risk_data.get("financial_risks") or []),
            sector_risks=_dedupe_strings(risk_data.get("sector_risks") or []),
            major_risks=_dedupe_strings(risk_data.get("major_risks") or []),
            alternative_scenarios=_dedupe_strings(risk_data.get("alternative_scenarios") or []),
            agent_conflicts=_dedupe_strings(risk_data.get("agent_conflicts") or []),
            explanation=risk_data.get("explanation"),
            risk_basis=risk_data.get("risk_basis"),
            warnings=_dedupe_strings(risk_data.get("warnings") or []),
            data_limitations=_dedupe_strings(risk_data.get("data_limitations") or []),
        )
    else:
        risk_section = RiskSection(available=False, status=risk_status)
    risk_section.narrative = _build_risk_narrative(risk_section, company_name)

    # ── Section F: Conflicting Findings ───────────────────────────────────────
    signal_matrix: Dict[str, Optional[str]] = {
        "fundamental": fund_section.signal if fund_section.available else f"UNAVAILABLE ({fund_section.status.upper()})",
        "technical": tech_section.signal.upper() if (tech_section.available and tech_section.signal) else f"UNAVAILABLE ({tech_section.status.upper()})",
        "news": news_section.overall_sentiment.upper() if (news_section.available and news_section.overall_sentiment) else f"UNAVAILABLE ({news_section.status.upper()})",
        "risk": risk_section.risk_level.replace("_", " ").upper() if (risk_section.available and risk_section.risk_level) else f"UNAVAILABLE ({risk_section.status.upper()})",
    }

    news_conflicts = _dedupe_strings(news_section.conflicting_reports)
    raw_cross_conflicts = _dedupe_strings(
        list(payload.get("conflicting_findings") or [])
        + list(payload.get("conflicts") or [])
        + list(risk_section.agent_conflicts)
    )
    # Separate news-internal items from cross-agent items cleanly
    cross_conflicts = [
        c for c in raw_cross_conflicts
        if not c.lower().startswith("internal news conflict:")
    ]
    checked_agents = [
        name for name, sec in (
            ("fundamental", fund_section),
            ("technical", tech_section),
            ("news", news_section),
            ("risk", risk_section),
        )
        if sec.available
    ]
    unavailable_agents = [a for a in AGENT_ORDER if a not in checked_agents]
    total_conflicts = len(cross_conflicts) + len(news_conflicts)

    conflicts_section = ConflictingFindingsSection(
        status="available" if len(checked_agents) >= 2 else "partial",
        has_conflicts=total_conflicts > 0,
        total_conflicts=total_conflicts,
        checked_agents=checked_agents,
        unavailable_agents=unavailable_agents,
        signal_matrix=signal_matrix,
        cross_agent_conflicts=cross_conflicts,
        news_conflicts=news_conflicts,
        explanation=_build_conflict_explanation(cross_conflicts, news_conflicts, unavailable_agents),
    )

    # ── Section G: Sources, Timestamps & Limitations ──────────────────────────
    missing_sections: List[str] = []
    if not description:
        missing_sections.append("Company business description unavailable from profile source.")
    if not sector:
        missing_sections.append("Company sector metadata unavailable.")
    if not industry:
        missing_sections.append("Company industry metadata unavailable.")
    for ag_name, sec in (
        ("fundamental", fund_section),
        ("technical", tech_section),
        ("news", news_section),
        ("risk", risk_section),
    ):
        if not sec.available:
            missing_sections.append(
                f"{AGENT_LABELS[ag_name]} section unavailable (status: {sec.status})."
            )
    if tech_section.available and not tech_section.series:
        missing_sections.append("Historical price series unavailable for visual technical charts.")
    if fund_section.available and fund_section.peer_comparison and "requires sector benchmark" in fund_section.peer_comparison.lower():
        missing_sections.append("Reliable peer comparison benchmark data unavailable in database.")

    all_warnings = _dedupe_strings(
        list(payload.get("warnings") or [])
        + fund_section.warnings
        + tech_section.warnings
        + news_section.warnings
        + risk_section.warnings
    )
    all_limitations = _dedupe_strings(
        list(payload.get("data_limitations") or [])
        + list(payload.get("limitations") or [])
        + list(payload.get("missing_data") or [])
        + fund_section.data_limitations
        + tech_section.data_limitations
        + news_section.data_limitations
        + risk_section.data_limitations
    )

    uncertainty_notes: List[str] = [
        "Historical price trends, moving averages, RSI, MACD, volatility, and drawdowns reflect past market behavior and cannot guarantee future returns."
    ]
    if conflicts_section.has_conflicts:
        uncertainty_notes.append(
            "Divergent conclusions across agents or news sources indicate heightened analytical uncertainty."
        )
    if unavailable_agents:
        uncertainty_notes.append(
            f"Incomplete agent coverage ({', '.join(unavailable_agents)}) limits cross-validation of findings."
        )
    if fund_section.reporting_period:
        uncertainty_notes.append(
            f"Financial statement ratios reflect reporting period ending {fund_section.reporting_period} and may lag real-time corporate developments."
        )

    sources = _build_sources_list(
        raw_data_sources=list(payload.get("data_sources") or []),
        news_articles=parsed_articles,
        db_source_docs=db_source_docs,
        retrieved_at=retrieved_at,
        fundamental_source=fund_section.data_source,
        technical_available=tech_section.available,
    )

    price_date_range: Optional[str] = None
    if trend_summary and trend_summary.start_date and trend_summary.end_date:
        price_date_range = f"{trend_summary.start_date} to {trend_summary.end_date}"

    sources_section = SourcesAndLimitationsSection(
        report_generated_at=generated_at,
        data_retrieved_at=retrieved_at,
        analysis_period=period,
        financial_reporting_period=fund_section.reporting_period,
        price_date_range=price_date_range,
        sources=sources,
        missing_sections=_dedupe_strings(missing_sections),
        data_limitations=all_limitations,
        warnings=all_warnings,
        uncertainty_notes=_dedupe_strings(uncertainty_notes),
    )

    # Determine workflow status & completeness safely
    raw_wf_status = str(payload.get("workflow_status") or "").lower()
    if raw_wf_status not in {"completed", "partial", "failed"}:
        if len(checked_agents) == len(AGENT_ORDER):
            raw_wf_status = "completed"
        elif checked_agents:
            raw_wf_status = "partial"
        else:
            raw_wf_status = "failed"

    raw_completeness = str(payload.get("report_completeness") or "").lower()
    if raw_completeness not in {"complete_full", "complete_selective", "partial", "unavailable"}:
        if len(checked_agents) == len(AGENT_ORDER):
            raw_completeness = "complete_full"
        elif raw_wf_status == "completed" and checked_agents:
            raw_completeness = "complete_selective"
        elif checked_agents:
            raw_completeness = "partial"
        else:
            raw_completeness = "unavailable"

    exec_summary = _build_executive_summary(
        company_overview,
        fund_section,
        tech_section,
        news_section,
        risk_section,
        conflicts_section,
        sources_section.missing_sections,
    )

    doc = ResearchReportDocument(
        report_id=report_id,
        task_id=task_id or payload.get("task_id"),
        narrative_engine="deterministic",
        workflow_status=raw_wf_status,  # type: ignore[arg-type]
        report_completeness=raw_completeness,  # type: ignore[arg-type]
        ready_for_report=bool(payload.get("ready_for_report", len(checked_agents) > 0)),
        executive_summary=exec_summary,
        agent_statuses=statuses,
        company_overview=company_overview,
        fundamental_analysis=fund_section,
        technical_analysis=tech_section,
        news_and_sentiment=news_section,
        risk_assessment=risk_section,
        conflicting_findings=conflicts_section,
        sources_and_limitations=sources_section,
    )

    if use_llm and checked_agents:
        polished, engine = _try_llm_polish_narratives(doc)
        if polished:
            doc.narrative_engine = engine
            doc.executive_summary = polished["executive_summary"]
            doc.fundamental_analysis.narrative = polished["fundamental_narrative"]
            doc.technical_analysis.narrative = polished["technical_narrative"]
            doc.news_and_sentiment.narrative = polished["news_narrative"]
            doc.risk_assessment.narrative = polished["risk_narrative"]
            doc.conflicting_findings.explanation = polished["conflict_narrative"]

    return doc


def build_report_from_task(
    db: Session,
    task: ResearchTask,
    *,
    existing_report: Optional[ResearchReport] = None,
    use_llm: bool = False,
) -> ResearchReportDocument:
    """
    Reconstructs a complete Module 8 ResearchReportDocument from persisted
    ResearchTask, AgentResult, SourceDocument, and ResearchReport rows.
    """
    report_row = existing_report or get_report_by_task(db, task.task_id)
    stored_content = dict(report_row.report_content) if (report_row and isinstance(report_row.report_content, dict)) else {}

    agent_rows = get_all_agent_results_for_task(db, task.task_id)
    db_sources = (
        db.query(SourceDocument)
        .filter(SourceDocument.task_id == task.task_id)
        .order_by(SourceDocument.retrieved_at.asc())
        .all()
    )

    # Reconstruct agent outputs & statuses from AgentResult rows (fallback to stored_content)
    payload: Dict[str, Any] = dict(stored_content)
    payload.setdefault("ticker", task.ticker_symbol)
    payload.setdefault("market", task.market)
    payload.setdefault("period", task.requested_period)
    payload["task_id"] = str(task.task_id)

    reconstructed_statuses: Dict[str, Dict[str, Any]] = {}
    status_norm_map = {
        AgentStatus.COMPLETED: "completed",
        AgentStatus.FAILED: "failed",
        AgentStatus.SKIPPED: "skipped",
        AgentStatus.RUNNING: "running",
        AgentStatus.PENDING: "pending",
    }

    for row in agent_rows:
        ag_name = row.agent_name.value if hasattr(row.agent_name, "value") else str(row.agent_name)
        st_val = status_norm_map.get(row.status, str(row.status).lower())
        out_json = dict(row.output_json) if isinstance(row.output_json, dict) else None
        attempts = 0
        if out_json and isinstance(out_json.get("_execution_meta"), dict):
            attempts = int(out_json["_execution_meta"].get("attempts") or 0)
            out_json.pop("_execution_meta", None)
        reconstructed_statuses[ag_name] = {
            "agent": ag_name,
            "status": st_val,
            "attempts": attempts,
            "errors": [row.error_message] if row.error_message else [],
        }
        if out_json is not None and not payload.get(ag_name):
            payload[ag_name] = out_json

    return build_report_document(
        payload,
        report_id=str(report_row.report_id) if report_row else None,
        task_id=str(task.task_id),
        metadata=payload.get("metadata"),
        agent_statuses=reconstructed_statuses or payload.get("agent_statuses"),
        db_source_docs=db_sources,
        db=db,
        use_llm=use_llm,
    )


def save_or_update_module8_report(
    db: Session,
    task_id: uuid.UUID,
    document: ResearchReportDocument,
    *,
    base_report_content: Optional[Dict[str, Any]] = None,
) -> ResearchReport:
    """
    Persists a Module 8 ResearchReportDocument into research_reports.report_content
    under the 'module8_report' key while preserving all Module 7 fields intact.
    """
    existing = get_report_by_task(db, task_id)
    merged: Dict[str, Any] = {}
    if existing and isinstance(existing.report_content, dict):
        merged.update(existing.report_content)
    if base_report_content:
        merged.update(base_report_content)

    # Preserve report_id on the serialized document once available
    if existing:
        document.report_id = str(existing.report_id)
    document.task_id = str(task_id)

    merged["module8_report"] = document.model_dump()
    limitations_text = "\n".join(
        _dedupe_strings(
            list(document.sources_and_limitations.missing_sections)
            + list(document.sources_and_limitations.data_limitations)
        )
    )

    if existing:
        existing.report_content = merged
        existing.summary = document.executive_summary
        existing.limitations = limitations_text
        db.commit()
        db.refresh(existing)
        return existing

    created = save_research_report(
        db=db,
        task_id=task_id,
        report_content=merged,
        summary=document.executive_summary,
        limitations=limitations_text,
    )
    # Stamp generated UUID into the stored JSON document too
    document.report_id = str(created.report_id)
    merged["module8_report"] = document.model_dump()
    created.report_content = merged
    db.commit()
    db.refresh(created)
    return created


def hydrate_report_from_row(
    db: Session,
    report_row: ResearchReport,
    task: ResearchTask,
) -> ResearchReportDocument:
    """
    Loads the persisted Module 8 document from ResearchReport if already built;
    otherwise smoothly constructs it from the legacy Module 7 payload + AgentResult rows.
    """
    content = report_row.report_content if isinstance(report_row.report_content, dict) else {}
    stored_m8 = content.get("module8_report")
    if isinstance(stored_m8, dict) and stored_m8.get("company_overview"):
        try:
            doc = ResearchReportDocument.model_validate(stored_m8)
            doc.report_id = str(report_row.report_id)
            doc.task_id = str(task.task_id)
            return doc
        except Exception:
            logger.warning("Stored module8_report for %s failed validation; rebuilding.", report_row.report_id)

    return build_report_from_task(db, task, existing_report=report_row, use_llm=False)
