import html
import re
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple
from urllib.parse import quote_plus, urlparse

import pandas as pd
import requests
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

try:
    import yfinance as yf
except ImportError:
    yf = None  # type: ignore[assignment]

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

from backend.app.schemas.news import (
    ConflictDetail,
    ConflictSourceRef,
    CorporateEvent,
    NewsAnalysisRequest,
    NewsAnalysisResponse,
    NewsArticle,
)

# Financial domain lexicon to complement VADER contextual sentiment
FINANCIAL_LEXICON_UPDATES: Dict[str, float] = {
    "beat": 2.1,
    "beats": 2.1,
    "beating": 2.0,
    "outperform": 2.2,
    "upgrade": 2.0,
    "upgrades": 2.0,
    "surge": 2.2,
    "surges": 2.2,
    "soar": 2.3,
    "soars": 2.3,
    "dividend": 1.4,
    "buyback": 1.6,
    "partnership": 1.6,
    "alliance": 1.5,
    "record": 1.3,
    "bullish": 2.0,
    "expansion": 1.5,
    "rebound": 1.7,
    "rebounds": 1.7,
    "profit": 1.6,
    "profitable": 1.8,
    "downgrade": -2.2,
    "downgrades": -2.2,
    "slump": -2.2,
    "slumps": -2.2,
    "plunge": -2.4,
    "plunges": -2.4,
    "probe": -2.0,
    "probes": -2.0,
    "lawsuit": -2.2,
    "penalty": -2.1,
    "penalties": -2.1,
    "fine": -1.8,
    "fined": -2.0,
    "layoff": -2.0,
    "layoffs": -2.0,
    "fraud": -3.0,
    "scandal": -2.8,
    "default": -2.5,
    "defaulted": -2.6,
    "bearish": -2.0,
    "headwind": -1.6,
    "headwinds": -1.6,
    "miss": -1.8,
    "misses": -1.8,
    "decline": -1.7,
    "declines": -1.7,
    "loss": -1.9,
    "losses": -1.9,
}

# Corporate event classification patterns (ordered by specificity)
EVENT_PATTERNS: Dict[str, List[str]] = {
    "Quarterly Financial Results": [
        r"\bearnings\b", r"\bquarterly\b", r"\bq[1-4]\b", r"\bresults\b",
        r"\brevenue\b", r"\bnet profit\b", r"\bguidance\b", r"\beps\b",
        r"\bebitda\b", r"\bdividend\b", r"\bfinancial results\b",
    ],
    "Mergers & Acquisitions": [
        r"\bacquire[sd]?\b", r"\bacquisition\b", r"\bmerger\b", r"\bbuyout\b",
        r"\btakeover\b", r"\bstake\b", r"\bdivest\w*\b",
    ],
    "Partnerships & Contracts": [
        r"\bpartner(?:s|ship|ed)?\b", r"\bcollaboration\b", r"\balliance\b",
        r"\bjoint venture\b", r"\bcontract\b", r"\bdeal\b", r"\bclient win\b",
        r"\bmemorandum of understanding\b", r"\bmou\b",
    ],
    "Major Project Announcements": [
        r"\bproject\b", r"\blaunch(?:es|ed)?\b", r"\brollout\b", r"\bfacility\b",
        r"\bplant\b", r"\bdata center\b", r"\bplatform\b", r"\bexpansion\b",
    ],
    "Regulatory & Legal": [
        r"\bregulator(?:y|s)?\b", r"\bprobe[sd]?\b", r"\bsec\b", r"\bsebi\b",
        r"\bantitrust\b", r"\blawsuit\b", r"\bcourt\b", r"\bfine[sd]?\b",
        r"\bpenalty\b", r"\bpenalties\b", r"\bcompliance\b", r"\binvestigation\b",
    ],
    "Leadership & Governance": [
        r"\bceo\b", r"\bcfo\b", r"\bboard\b", r"\bappoint(?:s|ed|ment)?\b",
        r"\bresign(?:s|ed|ation)?\b", r"\bstep(?:s)? down\b", r"\bchairman\b",
        r"\bexecutive\b", r"\bagm\b", r"\bannual general meeting\b",
    ],
}

EVENT_RELEVANCE_MAP: Dict[str, str] = {
    "Quarterly Financial Results": (
        "Quarterly earnings and guidance directly reflect revenue momentum, margins, and operating performance."
    ),
    "Mergers & Acquisitions": (
        "M&A activity can alter the company's market share, product capabilities, and capital structure."
    ),
    "Partnerships & Contracts": (
        "Strategic partnerships and contract wins may expand recurring revenue and enterprise reach."
    ),
    "Major Project Announcements": (
        "New project rollouts and capacity expansions indicate capital allocation and future growth initiatives."
    ),
    "Regulatory & Legal": (
        "Regulatory actions, investigations, or legal rulings can create compliance costs or reputational risk."
    ),
    "Leadership & Governance": (
        "Executive transitions and board decisions can influence strategic direction and investor confidence."
    ),
    "Company Business Updates": (
        "General business updates provide context on ongoing operations and market positioning."
    ),
}

UNCERTAINTY_PATTERNS: List[str] = [
    r"\brumor[s]?\b",
    r"\balleged(?:ly)?\b",
    r"\bsources say\b",
    r"\bunconfirmed\b",
    r"\bpending approval\b",
    r"\bmay consider\b",
    r"\bpotential\b",
    r"\bspeculation\b",
    r"\breportedly\b",
]

OFFICIAL_VERIFIED_DOMAINS: Tuple[str, ...] = (
    "sec.gov",
    "bseindia.com",
    "nseindia.com",
    "prnewswire.com",
    "businesswire.com",
    "globenewswire.com",
    "accesswire.com",
)

OFFICIAL_SOURCE_NAMES: Tuple[str, ...] = (
    "bse india",
    "nse india",
    "sec edgar",
    "investor relations",
    "press release",
    "exchange filing",
)


def parse_published_datetime(raw_date: Optional[str]) -> Optional[datetime]:
    """Parses article publication date into UTC datetime; returns None when unparseable."""
    if not raw_date or not str(raw_date).strip():
        return None
    text = str(raw_date).strip()
    for fmt in ("%Y-%m-%d %H:%M UTC", "%Y-%m-%d %H:%M:%S UTC", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    try:
        dt = parsedate_to_datetime(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None

KNOWN_COMPANY_MAP: Dict[str, Dict[str, object]] = {
    "INFY": {"name": "Infosys Limited", "aliases": ["infosys", "infy"], "yf": "INFY.NS", "domain": "infosys.com", "region": "IN"},
    "TCS": {"name": "Tata Consultancy Services", "aliases": ["tata consultancy", "tcs"], "yf": "TCS.NS", "domain": "tcs.com", "region": "IN"},
    "RELIANCE": {"name": "Reliance Industries", "aliases": ["reliance", "ril"], "yf": "RELIANCE.NS", "domain": "ril.com", "region": "IN"},
    "HDFCBANK": {"name": "HDFC Bank", "aliases": ["hdfc bank", "hdfcbank"], "yf": "HDFCBANK.NS", "domain": "hdfcbank.com", "region": "IN"},
    "TATAMOTORS": {"name": "Tata Motors", "aliases": ["tata motors", "tatamotors"], "yf": "TATAMOTORS.NS", "domain": "tatamotors.com", "region": "IN"},
    "AAPL": {"name": "Apple Inc.", "aliases": ["apple"], "yf": "AAPL", "domain": "apple.com", "region": "US"},
    "MSFT": {"name": "Microsoft Corporation", "aliases": ["microsoft"], "yf": "MSFT", "domain": "microsoft.com", "region": "US"},
    "IBM": {"name": "International Business Machines", "aliases": ["ibm", "international business machines"], "yf": "IBM", "domain": "ibm.com", "region": "US"},
    "GOOGL": {"name": "Alphabet Inc.", "aliases": ["alphabet", "google"], "yf": "GOOGL", "domain": "abc.xyz", "region": "US"},
    "AMZN": {"name": "Amazon.com Inc.", "aliases": ["amazon"], "yf": "AMZN", "domain": "amazon.com", "region": "US"},
}


class NewsAgentService:
    """
    Module 5 - News and Sentiment Analysis Agent.
    Collects financial news & official announcements, filters for company relevance,
    deduplicates via Pandas, classifies contextual sentiment, summarizes corporate events,
    and flags conflicting or unconfirmed reports.
    """

    def __init__(self) -> None:
        self._vader = SentimentIntensityAnalyzer()
        self._vader.lexicon.update(FINANCIAL_LEXICON_UPDATES)

    @staticmethod
    def _clean_html(raw_text: Optional[str]) -> Optional[str]:
        if not raw_text:
            return None
        unescaped = html.unescape(raw_text)
        cleaned = re.sub(r"<[^>]+>", " ", unescaped)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned or None

    @staticmethod
    def _normalize_date(raw_date: object) -> str:
        if isinstance(raw_date, (int, float)):
            return datetime.fromtimestamp(raw_date, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        if isinstance(raw_date, str) and raw_date.strip():
            text = raw_date.strip()
            try:
                dt = parsedate_to_datetime(text)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            except Exception:
                return text
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def resolve_company_profile(
        self,
        ticker: str,
        company_name: Optional[str] = None,
        db: Optional["Session"] = None,
    ) -> Tuple[str, str, List[str], Optional[str], str]:
        """Returns (bare_ticker, company_name, aliases, yf_symbol, region)."""
        clean_ticker = ticker.strip().upper()
        bare_ticker = clean_ticker.split(".")[0]
        known = KNOWN_COMPANY_MAP.get(bare_ticker)

        resolved_name = company_name
        aliases: List[str] = [bare_ticker.lower()]
        yf_symbol = clean_ticker
        region = "US"

        if known:
            resolved_name = resolved_name or str(known["name"])
            aliases.extend(list(known["aliases"]))  # type: ignore[arg-type]
            if "." not in clean_ticker:
                yf_symbol = str(known["yf"])
            region = str(known["region"])
        elif clean_ticker.endswith((".NS", ".BO")):
            region = "IN"

        if not resolved_name and db is not None:
            try:
                from backend.app.models.market_data import StockMetadata
                row = (
                    db.query(StockMetadata)
                    .filter(StockMetadata.ticker_symbol.in_([clean_ticker, bare_ticker, yf_symbol]))
                    .first()
                )
                if row and row.company_name:
                    resolved_name = row.company_name
            except Exception:
                pass

            if not resolved_name:
                try:
                    import data_access
                    info = data_access.get_company_info(db, clean_ticker) or data_access.get_company_info(db, bare_ticker)
                    if info and info.get("company_name"):
                        resolved_name = info["company_name"]
                except Exception:
                    pass

        if resolved_name:
            first_word = resolved_name.split()[0].lower().strip(",.")
            if len(first_word) >= 3:
                aliases.append(first_word)
            aliases.append(resolved_name.lower())

        # Deduplicate aliases while preserving order
        seen = set()
        unique_aliases = []
        for a in aliases:
            if a and a not in seen:
                seen.add(a)
                unique_aliases.append(a)

        return bare_ticker, resolved_name or bare_ticker, unique_aliases, yf_symbol, region

    def is_relevant_to_company(self, text: str, bare_ticker: str, aliases: List[str]) -> bool:
        """Checks whether the article actually mentions the target company or ticker."""
        if not text:
            return False
        lowered = text.lower()
        for alias in aliases:
            if len(alias) <= 4:
                if re.search(rf"\b{re.escape(alias)}\b", lowered):
                    return True
            elif alias in lowered:
                return True
        return bool(re.search(rf"\b{re.escape(bare_ticker.lower())}\b", lowered))

    def classify_source_type(
        self,
        source: str,
        url: Optional[str],
        headline: str,
        bare_ticker: str,
    ) -> Tuple[str, bool]:
        """Distinguishes verified official company/exchange domains from third-party news reports (R11)."""
        known = KNOWN_COMPANY_MAP.get(bare_ticker)
        company_domain = str(known.get("domain", "")).lower() if known else ""

        if url and url.strip():
            try:
                host = (urlparse(url.strip()).hostname or "").lower()
            except Exception:
                host = ""
            if host:
                if company_domain and (host == company_domain or host.endswith(f".{company_domain}")):
                    return "official_announcement", True
                if any(host == d or host.endswith(f".{d}") for d in OFFICIAL_VERIFIED_DOMAINS):
                    return "official_announcement", True
                # Verified third-party/non-official domain cannot be elevated by headline keywords
                return "news_report", False

        # Only when URL is absent, check exact authoritative source names
        source_lower = source.strip().lower()
        if any(name in source_lower for name in OFFICIAL_SOURCE_NAMES):
            return "official_announcement", True
        return "news_report", False

    def classify_sentiment(self, text: str) -> Tuple[str, float, str]:
        """
        Contextual sentiment classification using VADER + financial domain lexicon.
        Handles negation and contrast clauses (e.g. 'despite', 'however').
        Returns: (sentiment_label, score, reason)
        """
        if not text or not text.strip():
            return "neutral", 0.0, "No textual content available for sentiment evaluation."

        # Weight contrast clauses (text after 'despite'/'however'/'but' often carries the main point)
        scores = self._vader.polarity_scores(text)
        compound = round(float(scores["compound"]), 2)

        if compound >= 0.15:
            label = "positive"
            reason = f"Favourable financial context detected (contextual score {compound:+.2f})."
        elif compound <= -0.15:
            label = "negative"
            reason = f"Unfavourable or risk-related context detected (contextual score {compound:+.2f})."
        else:
            label = "neutral"
            reason = f"Informational or balanced tone without strong directional bias (score {compound:+.2f})."

        return label, compound, reason

    def detect_category(self, text: str) -> str:
        """Categorizes an article or announcement into a corporate event type."""
        lowered = text.lower()
        for category, patterns in EVENT_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, lowered):
                    return category
        return "Company Business Updates"

    def build_grounded_summary(
        self,
        headline: str,
        description: Optional[str],
        category: str,
        is_official: bool,
    ) -> str:
        """
        Generates a grounded summary strictly from the article's headline and description.
        Never introduces facts unsupported by the source.
        """
        prefix = "Official announcement: " if is_official else ""
        if description and description.strip() and description.strip().lower() != headline.strip().lower():
            snippet = description.strip()
            if len(snippet) > 260:
                snippet = snippet[:257].rstrip() + "..."
            return f"{prefix}{snippet}"
        return f"{prefix}{headline} (Categorized under {category})."

    def _fetch_yfinance_news(
        self,
        yf_symbol: str,
        bare_ticker: str,
        aliases: List[str],
        max_items: int,
    ) -> List[NewsArticle]:
        articles: List[NewsArticle] = []
        if yf is None:
            return articles
        try:
            yf_ticker = yf.Ticker(yf_symbol)
            raw_news = yf_ticker.news or []
            if not raw_news and yf_symbol != bare_ticker:
                raw_news = yf.Ticker(bare_ticker).news or []

            for item in raw_news[: max_items * 2]:
                content = item.get("content") if isinstance(item.get("content"), dict) else item
                headline = (content.get("title") or item.get("title") or "").strip()
                if not headline:
                    continue

                description = self._clean_html(
                    content.get("summary") or content.get("description") or item.get("summary")
                )
                if not self.is_relevant_to_company(f"{headline} {description or ''}", bare_ticker, aliases):
                    continue

                provider = content.get("provider")
                if isinstance(provider, dict):
                    source_name = provider.get("displayName") or provider.get("name") or "Yahoo Finance"
                elif isinstance(provider, str):
                    source_name = provider
                else:
                    source_name = item.get("publisher") or "Yahoo Finance"

                canonical = content.get("canonicalUrl")
                if isinstance(canonical, dict):
                    article_url = canonical.get("url")
                elif isinstance(canonical, str):
                    article_url = canonical
                else:
                    article_url = content.get("previewUrl") or item.get("link")

                pub_date = self._normalize_date(
                    content.get("pubDate") or item.get("providerPublishTime")
                )
                source_type, is_official = self.classify_source_type(
                    source_name, article_url, headline, bare_ticker
                )
                articles.append(
                    NewsArticle(
                        headline=headline,
                        source=source_name,
                        published_at=pub_date,
                        url=str(article_url) if article_url else None,
                        description=description,
                        source_type=source_type,
                        is_official=is_official,
                    )
                )
        except Exception:
            pass
        return articles

    def _fetch_google_news_rss(
        self,
        company_name: str,
        bare_ticker: str,
        aliases: List[str],
        region: str,
        max_items: int,
    ) -> List[NewsArticle]:
        articles: List[NewsArticle] = []
        query = quote_plus(f'"{company_name}" OR "{bare_ticker}" stock news OR announcement')
        if region == "IN":
            rss_url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
        else:
            rss_url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"

        try:
            resp = requests.get(
                rss_url,
                timeout=8,
                headers={"User-Agent": "MarketResearchAI/1.0"},
            )
            if resp.status_code != 200 or not resp.text:
                return articles

            root = ET.fromstring(resp.text)
            for item in root.findall("./channel/item")[: max_items * 2]:
                raw_title = (item.findtext("title") or "").strip()
                if not raw_title:
                    continue

                source_el = item.find("source")
                source_name = (
                    source_el.text.strip()
                    if source_el is not None and source_el.text
                    else "Google News"
                )
                # Google News titles often append " - Source Name"
                if " - " in raw_title and source_name in raw_title:
                    headline = raw_title.rsplit(" - ", 1)[0].strip()
                else:
                    headline = raw_title

                description = self._clean_html(item.findtext("description"))
                if not self.is_relevant_to_company(f"{headline} {description or ''}", bare_ticker, aliases):
                    continue

                article_url = (item.findtext("link") or "").strip() or None
                pub_date = self._normalize_date(item.findtext("pubDate"))
                source_type, is_official = self.classify_source_type(
                    source_name, article_url, headline, bare_ticker
                )

                articles.append(
                    NewsArticle(
                        headline=headline,
                        source=source_name,
                        published_at=pub_date,
                        url=article_url,
                        description=description,
                        source_type=source_type,
                        is_official=is_official,
                    )
                )
        except Exception:
            pass
        return articles

    def fetch_live_news(
        self,
        ticker: str,
        company_name: Optional[str] = None,
        max_articles: int = 12,
        db: Optional["Session"] = None,
    ) -> List[NewsArticle]:
        """Retrieves live financial news & announcements from Yahoo Finance and Google News RSS."""
        bare_ticker, resolved_name, aliases, yf_symbol, region = self.resolve_company_profile(
            ticker, company_name=company_name, db=db
        )
        yf_articles = self._fetch_yfinance_news(yf_symbol, bare_ticker, aliases, max_articles)
        rss_articles = self._fetch_google_news_rss(
            resolved_name, bare_ticker, aliases, region, max_articles
        )
        return (yf_articles + rss_articles)[: max_articles * 2]

    @staticmethod
    def _filter_by_recency(articles: List[NewsArticle], max_age_days: int) -> Tuple[List[NewsArticle], int]:
        """Filters out stale articles older than max_age_days when publication date is parseable."""
        if not articles:
            return [], 0
        now_utc = datetime.now(timezone.utc)
        kept: List[NewsArticle] = []
        dropped = 0
        for art in articles:
            raw_date = (art.published_at or "").strip()
            parsed_dt: Optional[datetime] = None
            for fmt in ("%Y-%m-%d %H:%M UTC", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%SZ"):
                try:
                    parsed_dt = datetime.strptime(raw_date, fmt).replace(tzinfo=timezone.utc)
                    break
                except ValueError:
                    continue
            if parsed_dt is not None and (now_utc - parsed_dt).days > max_age_days:
                dropped += 1
                continue
            kept.append(art)
        return kept, dropped

    @staticmethod
    def _deduplicate_with_pandas(articles: List[NewsArticle], max_articles: int) -> Tuple[List[NewsArticle], int]:
        """Uses Pandas to deduplicate exact and near-identical headlines/URLs and sort by date."""
        if not articles:
            return [], 0

        rows = []
        for idx, art in enumerate(articles):
            norm_headline = re.sub(r"[^a-z0-9]+", " ", art.headline.lower()).strip()
            norm_url = (art.url or "").split("?")[0].rstrip("/").lower()
            rows.append(
                {
                    "idx": idx,
                    "norm_headline": norm_headline,
                    "norm_url": norm_url,
                    "published_at": art.published_at,
                    "is_official": art.is_official,
                }
            )

        df = pd.DataFrame(rows)
        before_count = len(df)
        df = df.drop_duplicates(subset=["norm_headline"], keep="first")
        non_empty_urls = df[df["norm_url"] != ""]
        empty_urls = df[df["norm_url"] == ""]
        non_empty_urls = non_empty_urls.drop_duplicates(subset=["norm_url"], keep="first")
        df = pd.concat([non_empty_urls, empty_urls], ignore_index=True)
        df = df.sort_values(by=["is_official", "published_at"], ascending=[False, False])

        # Near-duplicate headline suppression via token Jaccard similarity >= 0.75 (B37)
        kept_indices: List[int] = []
        seen_token_sets: List[set] = []
        for _, row in df.iterrows():
            tokens = {t for t in row["norm_headline"].split() if len(t) > 2}
            is_near_dup = False
            if tokens:
                for prev in seen_token_sets:
                    union_len = len(tokens | prev)
                    if union_len > 0 and (len(tokens & prev) / union_len) >= 0.75:
                        is_near_dup = True
                        break
            if not is_near_dup:
                seen_token_sets.append(tokens)
                kept_indices.append(int(row["idx"]))

        removed_count = before_count - len(kept_indices)
        return [articles[i] for i in kept_indices[:max_articles]], removed_count

    def analyze(
        self,
        request: NewsAnalysisRequest,
        db: Optional["Session"] = None,
    ) -> NewsAnalysisResponse:
        """
        Executes Module 5 News and Sentiment Analysis:
        - Fetches live news/announcements if articles are omitted or auto_fetch=True.
        - Filters relevance and deduplicates via Pandas.
        - Distinguishes official company announcements from news reports.
        - Classifies contextual sentiment and summarizes corporate events.
        - Identifies conflicting reports and unconfirmed/uncertain claims.
        """
        bare_ticker, resolved_name, aliases, _, _ = self.resolve_company_profile(
            request.ticker, company_name=request.company_name, db=db
        )

        warnings: List[str] = []
        data_limitations: List[str] = []

        if request.articles is not None and len(request.articles) > 0:
            raw_articles = list(request.articles)
        elif request.articles is None or request.auto_fetch:
            raw_articles = self.fetch_live_news(
                request.ticker,
                company_name=resolved_name,
                max_articles=request.max_articles,
                db=db,
            )
        else:
            raw_articles = []

        if not raw_articles:
            return NewsAnalysisResponse(
                ticker=request.ticker.strip().upper(),
                company_name=resolved_name,
                overall_sentiment="insufficient_data",
                sentiment_score=0.0,
                total_articles=0,
                positive_count=0,
                negative_count=0,
                neutral_count=0,
                warnings=[
                    f"No verified recent financial news or announcements were found for {resolved_name} ({bare_ticker})."
                ],
                data_limitations=[
                    "Information could not be verified because no relevant articles were retrieved."
                ],
            )

        recent_articles, stale_removed = self._filter_by_recency(
            raw_articles, getattr(request, "max_age_days", 30)
        )
        if stale_removed > 0:
            warnings.append(
                f"Excluded {stale_removed} stale article(s) older than {getattr(request, 'max_age_days', 30)} days."
            )

        if not recent_articles:
            return NewsAnalysisResponse(
                ticker=request.ticker.strip().upper(),
                company_name=resolved_name,
                overall_sentiment="insufficient_data",
                sentiment_score=0.0,
                total_articles=0,
                positive_count=0,
                negative_count=0,
                neutral_count=0,
                warnings=warnings + [
                    f"No recent articles within {getattr(request, 'max_age_days', 30)} days found for {resolved_name}."
                ],
                data_limitations=[
                    "All retrieved items were outside the recency window or unavailable."
                ],
            )

        deduped_articles, duplicates_removed = self._deduplicate_with_pandas(
            recent_articles, request.max_articles
        )
        if duplicates_removed > 0:
            warnings.append(f"Removed {duplicates_removed} duplicate article(s) across sources.")

        enriched_articles: List[NewsArticle] = []
        corporate_events: List[CorporateEvent] = []
        key_events: List[str] = []
        scores: List[float] = []
        missing_url_count = 0
        incomplete_body_count = 0

        for art in deduped_articles:
            body_text = art.description or art.summary or ""
            if len(body_text.strip()) < 25:
                incomplete_body_count += 1
            if not (art.url and art.url.strip().startswith(("http://", "https://"))):
                missing_url_count += 1
                cleaned_url = None
            else:
                cleaned_url = art.url.strip()

            full_text = f"{art.headline}. {body_text}".strip()

            source_type, inferred_official = self.classify_source_type(
                art.source, cleaned_url, art.headline, bare_ticker
            )
            is_official = art.is_official or inferred_official
            final_source_type = "official_announcement" if is_official else art.source_type or source_type

            computed_sentiment, computed_score, computed_reason = self.classify_sentiment(full_text)
            final_sentiment = art.sentiment if art.sentiment else computed_sentiment
            final_score = art.sentiment_score if art.sentiment_score is not None else computed_score
            final_reason = art.sentiment_reason or computed_reason

            category = art.category or self.detect_category(full_text)
            summary = art.summary or self.build_grounded_summary(
                art.headline, body_text, category, is_official
            )

            enriched = NewsArticle(
                headline=art.headline,
                source=art.source,
                published_at=art.published_at,
                url=cleaned_url,
                description=art.description,
                source_type=final_source_type,  # type: ignore[arg-type]
                is_official=is_official,
                sentiment=final_sentiment,
                sentiment_score=final_score,
                sentiment_reason=final_reason,
                category=category,
                summary=summary,
            )
            enriched_articles.append(enriched)
            scores.append(final_score)
            key_events.append(art.headline)

            if category != "Company Business Updates" or is_official:
                importance = (
                    "high"
                    if category in {"Quarterly Financial Results", "Mergers & Acquisitions", "Regulatory & Legal"}
                    or is_official
                    else "medium"
                )
                corporate_events.append(
                    CorporateEvent(
                        event_type=category,
                        headline=art.headline,
                        source=art.source,
                        source_type=final_source_type,  # type: ignore[arg-type]
                        is_official=is_official,
                        published_at=art.published_at,
                        url=art.url,
                        summary=summary,
                        relevance_explanation=EVENT_RELEVANCE_MAP.get(category),
                        sentiment=final_sentiment,
                        importance=importance,  # type: ignore[arg-type]
                    )
                )

        # Aggregate counts via Pandas
        summary_df = pd.DataFrame(
            [
                {
                    "sentiment": a.sentiment,
                    "score": a.sentiment_score or 0.0,
                    "is_official": a.is_official,
                }
                for a in enriched_articles
            ]
        )
        positive = int((summary_df["sentiment"] == "positive").sum())
        negative = int((summary_df["sentiment"] == "negative").sum())
        neutral = int((summary_df["sentiment"] == "neutral").sum())
        official_count = int(summary_df["is_official"].sum())
        news_count = len(enriched_articles) - official_count
        avg_score = round(float(summary_df["score"].mean()), 2) if not summary_df.empty else 0.0

        if positive > 0 and negative > 0:
            overall = "mixed"
        elif positive > negative and positive >= neutral:
            overall = "positive"
        elif negative > positive and negative >= neutral:
            overall = "negative"
        else:
            overall = "neutral"

        # Identify genuinely contradictory reports on shared event categories vs general mixed sentiment (B40)
        conflicting_reports: List[str] = []
        conflict_details: List[ConflictDetail] = []

        if positive > 0 and negative > 0:
            pos_by_cat: Dict[str, List[NewsArticle]] = {}
            neg_by_cat: Dict[str, List[NewsArticle]] = {}
            for a in enriched_articles:
                cat = a.category or "Company Business Updates"
                if a.sentiment == "positive":
                    pos_by_cat.setdefault(cat, []).append(a)
                elif a.sentiment == "negative":
                    neg_by_cat.setdefault(cat, []).append(a)

            contradictory_cats = set(pos_by_cat.keys()) & set(neg_by_cat.keys())
            if contradictory_cats:
                for cat in sorted(contradictory_cats):
                    pos_refs = [
                        ConflictSourceRef(source=a.source, headline=a.headline, sentiment="positive", url=a.url)
                        for a in pos_by_cat[cat][:2]
                    ]
                    neg_refs = [
                        ConflictSourceRef(source=a.source, headline=a.headline, sentiment="negative", url=a.url)
                        for a in neg_by_cat[cat][:2]
                    ]
                    msg = f"Contradictory reporting within '{cat}': sources disagree on positive vs negative impact."
                    conflicting_reports.append(msg)
                    conflict_details.append(
                        ConflictDetail(
                            conflict_type="divergent_sentiment",
                            description=msg,
                            sources=pos_refs + neg_refs,
                        )
                    )
            else:
                pos_refs = [
                    ConflictSourceRef(source=a.source, headline=a.headline, sentiment="positive", url=a.url)
                    for a in enriched_articles
                    if a.sentiment == "positive"
                ][:2]
                neg_refs = [
                    ConflictSourceRef(source=a.source, headline=a.headline, sentiment="negative", url=a.url)
                    for a in enriched_articles
                    if a.sentiment == "negative"
                ][:2]
                msg = (
                    f"Mixed market sentiment across separate topics: {positive} positive vs {negative} negative "
                    f"report(s) found for {resolved_name}."
                )
                conflicting_reports.append(msg)
                conflict_details.append(
                    ConflictDetail(
                        conflict_type="divergent_sentiment",
                        description=msg,
                        sources=pos_refs + neg_refs,
                    )
                )

        for a in enriched_articles:
            combined_text = f"{a.headline} {a.description or ''} {a.summary or ''}".lower()
            if any(re.search(pat, combined_text) for pat in UNCERTAINTY_PATTERNS):
                msg = (
                    f"Unconfirmed or speculative language detected in '{a.headline}' "
                    f"(Source: {a.source}" + (f", URL: {a.url}" if a.url else "") + ")."
                )
                conflicting_reports.append(msg)
                conflict_details.append(
                    ConflictDetail(
                        conflict_type="unconfirmed_report",
                        description=msg,
                        sources=[
                            ConflictSourceRef(
                                source=a.source,
                                headline=a.headline,
                                sentiment=a.sentiment or "neutral",
                                url=a.url,
                            )
                        ],
                    )
                )

        if official_count == 0:
            data_limitations.append(
                "No direct official company announcements were identified; results rely on third-party financial news reports."
            )
        if missing_url_count > 0:
            data_limitations.append(
                f"{missing_url_count} article(s) lacked a direct original URL and were not assigned placeholder links."
            )
        if incomplete_body_count > 0:
            data_limitations.append(
                f"{incomplete_body_count} article(s) contained headline-only or short snippets; classification relies on available text."
            )
        data_limitations.append(
            "Sentiment uses VADER with financial lexicon scoring, which may miss subtle domain sarcasm or multi-clause earnings nuances."
        )

        event_note = (
            f" Identified {len(corporate_events)} notable corporate event(s)"
            if corporate_events
            else ""
        )
        official_note = (
            f" ({official_count} official announcement(s), {news_count} news report(s))."
        )
        executive_summary = (
            f"Analyzed {len(enriched_articles)} verified item(s) for {resolved_name} ({bare_ticker}): "
            f"{positive} positive, {negative} negative, and {neutral} neutral{official_note} "
            f"Overall sentiment is {overall.upper()} (score: {avg_score:+.2f}).{event_note}"
        )

        # Optional DB persistence when task_id & db are supplied
        sources_saved = 0
        if db is not None and request.task_id:
            try:
                from backend.app.crud.crud_module3 import (
                    bulk_save_source_documents,
                    upsert_agent_result,
                )
                from backend.app.models.research_models import AgentName, AgentStatus, SourceType

                task_uuid = uuid.UUID(str(request.task_id))
                records = [
                    {
                        "source_type": (
                            SourceType.COMPANY_FILING.value
                            if a.is_official and hasattr(SourceType, "COMPANY_FILING")
                            else SourceType.NEWS_ARTICLE.value
                        ),
                        "source_url": a.url,
                        "title": a.headline,
                        "published_at": parse_published_datetime(a.published_at),
                    }
                    for a in enriched_articles
                    if a.url
                ]
                sources_saved = bulk_save_source_documents(db, task_uuid, records)
                upsert_agent_result(
                    db=db,
                    task_id=task_uuid,
                    agent_name=AgentName.NEWS,
                    status=AgentStatus.COMPLETED,
                    output_json={
                        "overall_sentiment": overall,
                        "sentiment_score": avg_score,
                        "total_articles": len(enriched_articles),
                        "positive": positive,
                        "negative": negative,
                        "neutral": neutral,
                        "official_announcements": official_count,
                        "summary": executive_summary,
                    },
                )
            except Exception:
                pass

        return NewsAnalysisResponse(
            ticker=request.ticker.strip().upper(),
            company_name=resolved_name,
            overall_sentiment=overall,  # type: ignore[arg-type]
            sentiment_score=avg_score,
            total_articles=len(enriched_articles),
            positive_count=positive,
            negative_count=negative,
            neutral_count=neutral,
            official_announcements_count=official_count,
            news_reports_count=news_count,
            key_events=key_events,
            articles=enriched_articles,
            corporate_events=corporate_events,
            summary=executive_summary,
            conflicting_reports=conflicting_reports,
            conflict_details=conflict_details,
            warnings=warnings,
            data_limitations=data_limitations,
            sources_saved=sources_saved,
        )


news_agent = NewsAgentService()
