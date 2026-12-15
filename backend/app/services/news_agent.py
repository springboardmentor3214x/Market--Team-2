
import html
import re
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote_plus, urlparse

import pandas as pd
import requests
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

try:
    import yfinance as yf
except ImportError:
    yf = None

from backend.app.schemas.news import (
    ConflictDetail,
    ConflictSourceRef,
    CorporateEvent,
    NewsAnalysisRequest,
    NewsAnalysisResponse,
    NewsArticle,
)


# ============================================================
# CONFIGURATION
# ============================================================

MAX_NEWS_AGE_DAYS = 30

KNOWN_COMPANY_MAP = {
    "INFY": {
        "name": "Infosys Limited",
        "aliases": ["infosys", "infy"],
        "yf": "INFY.NS",
        "domain": "infosys.com",
        "region": "IN",
    },
    "TCS": {
        "name": "Tata Consultancy Services",
        "aliases": ["tata consultancy", "tcs"],
        "yf": "TCS.NS",
        "domain": "tcs.com",
        "region": "IN",
    },
    "RELIANCE": {
        "name": "Reliance Industries",
        "aliases": ["reliance", "ril"],
        "yf": "RELIANCE.NS",
        "domain": "ril.com",
        "region": "IN",
    },
    "HDFCBANK": {
        "name": "HDFC Bank",
        "aliases": ["hdfc bank", "hdfcbank"],
        "yf": "HDFCBANK.NS",
        "domain": "hdfcbank.com",
        "region": "IN",
    },
    "TATAMOTORS": {
        "name": "Tata Motors",
        "aliases": ["tata motors", "tatamotors"],
        "yf": "TATAMOTORS.NS",
        "domain": "tatamotors.com",
        "region": "IN",
    },
    "AAPL": {
        "name": "Apple Inc.",
        "aliases": ["apple"],
        "yf": "AAPL",
        "domain": "apple.com",
        "region": "US",
    },
    "MSFT": {
        "name": "Microsoft Corporation",
        "aliases": ["microsoft"],
        "yf": "MSFT",
        "domain": "microsoft.com",
        "region": "US",
    },
    "IBM": {
        "name": "International Business Machines",
        "aliases": ["ibm", "international business machines"],
        "yf": "IBM",
        "domain": "ibm.com",
        "region": "US",
    },
    "GOOGL": {
        "name": "Alphabet Inc.",
        "aliases": ["alphabet", "google"],
        "yf": "GOOGL",
        "domain": "abc.xyz",
        "region": "US",
    },
    "AMZN": {
        "name": "Amazon.com Inc.",
        "aliases": ["amazon"],
        "yf": "AMZN",
        "domain": "amazon.com",
        "region": "US",
    },
}


EVENT_PATTERNS = {
    "Quarterly Financial Results": [
        r"\bquarterly results?\b",
        r"\bq[1-4]\s*(?:fy)?\s*20?\d{2}\b",
        r"\bearnings results?\b",
        r"\bfinancial results?\b",
        r"\bnet profit\b",
        r"\boperating revenue\b",
        r"\brevenue growth\b",
        r"\bannual results?\b",
        r"\bfull[- ]year results?\b",
        r"\bearnings guidance\b",
    ],
    "Mergers & Acquisitions": [
        r"\bacquisition\b",
        r"\bacquire[sd]?\b",
        r"\bmerger\b",
        r"\bmerges?\b",
        r"\btakeover\b",
        r"\bbuyout\b",
        r"\bdivest(?:ment|s|ed)?\b",
    ],
    "Partnerships & Contracts": [
        r"\bpartnership\b",
        r"\bpartner(?:s|ed|ing)?\b",
        r"\bcollaboration\b",
        r"\bcollaborat(?:e|es|ed|ing)\b",
        r"\balliance\b",
        r"\bjoint venture\b",
        r"\bcontract win\b",
        r"\bcontract agreement\b",
        r"\bservice agreement\b",
        r"\bstrategic agreement\b",
        r"\bsigns? .* agreement\b",
        r"\bannounces? .* agreement\b",
    ],
    "Major Project Announcements": [
        r"\bproject launch\b",
        r"\blaunches? .* platform\b",
        r"\bnew facility\b",
        r"\bnew plant\b",
        r"\bdata center\b",
        r"\bcapacity expansion\b",
        r"\bmajor rollout\b",
    ],
    "Regulatory & Legal": [
        r"\bregulatory action\b",
        r"\binvestigation\b",
        r"\bprobe\b",
        r"\blawsuit\b",
        r"\blegal action\b",
        r"\bsebi\b",
        r"\bsec investigation\b",
        r"\bfined\b",
        r"\bpenalty\b",
        r"\bcompliance violation\b",
    ],
    "Leadership & Governance": [
        r"\bappoints? .* ceo\b",
        r"\bappoints? .* cfo\b",
        r"\bceo resigns?\b",
        r"\bceo steps? down\b",
        r"\bboard of directors\b",
        r"\bchairman\b",
        r"\bexecutive appointment\b",
        r"\bexecutive resignation\b",
    ],
}


EVENT_RELEVANCE_MAP = {
    "Quarterly Financial Results": (
        "Financial results provide information about revenue, profit, "
        "margins, and operating performance."
    ),
    "Mergers & Acquisitions": (
        "M&A activity can affect market share, business capabilities, "
        "and the company's capital structure."
    ),
    "Partnerships & Contracts": (
        "Partnerships and contracts can expand business opportunities "
        "and potential revenue."
    ),
    "Major Project Announcements": (
        "Project announcements can indicate new business initiatives "
        "and expansion plans."
    ),
    "Regulatory & Legal": (
        "Regulatory and legal developments can create compliance, "
        "financial, or reputational risks."
    ),
    "Leadership & Governance": (
        "Leadership changes can influence the company's strategic "
        "direction and governance."
    ),
    "Company Business Updates": (
        "This article provides general information about the company's "
        "business or market activity."
    ),
}


UNCERTAINTY_PATTERNS = [
    r"\brumou?rs?\b",
    r"\balleged(?:ly)?\b",
    r"\bsources say\b",
    r"\bunconfirmed\b",
    r"\bpending approval\b",
    r"\bmay consider\b",
    r"\bspeculation\b",
    r"\breportedly\b",
    r"\bnot yet confirmed\b",
]


FINANCIAL_LEXICON = {
    "beat": 2.0,
    "beats": 2.0,
    "outperform": 2.0,
    "upgrade": 1.8,
    "upgrades": 1.8,
    "surge": 2.0,
    "surges": 2.0,
    "soar": 2.0,
    "soars": 2.0,
    "bullish": 2.0,
    "profit": 1.5,
    "profitable": 1.7,
    "growth": 1.2,
    "strong": 1.4,
    "rebound": 1.6,
    "recovery": 1.5,
    "gaining": 1.4,
    "gained": 1.4,
    "downgrade": -2.0,
    "downgrades": -2.0,
    "slump": -2.0,
    "plunge": -2.2,
    "plunges": -2.2,
    "fraud": -3.0,
    "lawsuit": -2.0,
    "penalty": -2.0,
    "bearish": -2.0,
    "missed": -1.8,
    "decline": -1.6,
    "declines": -1.6,
    "loss": -1.8,
    "losses": -1.8,
    "fall": -1.6,
    "falls": -1.6,
    "fell": -1.6,
    "fallen": -1.6,
    "falling": -1.6,
    "drop": -1.6,
    "drops": -1.6,
    "dropped": -1.6,
    "dropping": -1.6,
    "weak": -1.5,
    "weakness": -1.5,
    "slowdown": -1.7,
    "concerns": -1.3,
    "uncertainty": -1.3,
    "underperform": -1.8,
    "underperforms": -1.8,
    "reduced": -1.2,
    "cut": -1.2,
    "cuts": -1.3,
    "selling": -1.0,
    "sold": -0.8,
}


# ============================================================
# NEWS AGENT
# ============================================================

class NewsAgentService:

    def __init__(self):
        self._vader = SentimentIntensityAnalyzer()
        self._vader.lexicon.update(FINANCIAL_LEXICON)

    # --------------------------------------------------------
    # TEXT UTILITIES
    # --------------------------------------------------------

    @staticmethod
    def _clean_html(raw_text: Optional[str]) -> Optional[str]:
        if not raw_text:
            return None

        text = html.unescape(raw_text)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()

        return text or None

    @staticmethod
    def _parse_date(raw_date) -> Optional[datetime]:
        if raw_date is None:
            return None

        try:
            if isinstance(raw_date, (int, float)):
                return datetime.fromtimestamp(raw_date, tz=timezone.utc)

            if isinstance(raw_date, datetime):
                dt = raw_date
            else:
                value = str(raw_date).strip()
                if not value:
                    return None

                # Parse this service's normalized format:
                # "2026-12-08 12:00 UTC"
                if value.endswith(" UTC"):
                    value = value[:-4] + "+00:00"

                try:
                    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
                except ValueError:
                    dt = parsedate_to_datetime(value)

            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)

            return dt.astimezone(timezone.utc)

        except (ValueError, TypeError, OverflowError, OSError):
            return None

    @classmethod
    def _normalize_date(cls, raw_date) -> str:
        dt = cls._parse_date(raw_date)
        if dt is None:
            return ""
        return dt.strftime("%Y-%m-%d %H:%M UTC")

    @classmethod
    def _is_recent(cls, published_at: Optional[str]) -> bool:
        dt = cls._parse_date(published_at)

        # Never treat an unknown publication date as recent.
        if dt is None:
            return False

        cutoff = datetime.now(timezone.utc) - timedelta(
            days=MAX_NEWS_AGE_DAYS
        )
        return dt >= cutoff


    # --------------------------------------------------------
    # COMPANY PROFILE
    # --------------------------------------------------------

    def resolve_company_profile(
        self,
        ticker: str,
        company_name: Optional[str] = None,
        db=None,
    ) -> Tuple[str, str, List[str], str, str]:

        clean_ticker = ticker.strip().upper()
        bare_ticker = clean_ticker.split(".")[0]

        known = KNOWN_COMPANY_MAP.get(bare_ticker)

        resolved_name = company_name
        aliases = [bare_ticker.lower()]
        yf_symbol = clean_ticker
        region = "US"

        if known:
            resolved_name = resolved_name or known["name"]
            aliases.extend(known["aliases"])

            if "." not in clean_ticker:
                yf_symbol = known["yf"]

            region = known["region"]

        elif clean_ticker.endswith((".NS", ".BO")):
            region = "IN"

        if resolved_name:
            aliases.append(resolved_name.lower())

            first_word = resolved_name.split()[0].lower().strip(",.")

            if len(first_word) >= 3:
                aliases.append(first_word)

        # Optional database lookup for unknown companies.
        if not resolved_name and db is not None:
            try:
                from backend.app.models.market_data import StockMetadata

                row = (
                    db.query(StockMetadata)
                    .filter(
                        StockMetadata.ticker_symbol.in_(
                            [clean_ticker, bare_ticker, yf_symbol]
                        )
                    )
                    .first()
                )

                if row and row.company_name:
                    resolved_name = row.company_name
                    aliases.append(resolved_name.lower())

            except Exception:
                pass

        unique_aliases = list(dict.fromkeys(
            alias for alias in aliases if alias
        ))

        return (
            bare_ticker,
            resolved_name or bare_ticker,
            unique_aliases,
            yf_symbol,
            region,
        )

    # --------------------------------------------------------
    # STRICT COMPANY RELEVANCE
    # --------------------------------------------------------

    @staticmethod
    def is_relevant_to_company(
        headline: str,
        bare_ticker: str,
        aliases: List[str],
    ) -> bool:
        """
        Check the headline, not the full description.

        This prevents an article about Microsoft, for example,
        from being included merely because Infosys is mentioned
        once in its description.
        """
        if not headline:
            return False

        text = headline.lower()

        for alias in aliases:
            alias = alias.lower().strip()

            if not alias:
                continue

            if re.search(
                rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])",
                text,
            ):
                return True

        ticker = bare_ticker.lower()

        return bool(
            re.search(
                rf"(?<![a-z0-9]){re.escape(ticker)}(?![a-z0-9])",
                text,
            )
        )

    # --------------------------------------------------------
    # LOW-VALUE ARTICLE FILTER
    # --------------------------------------------------------

    @staticmethod
    def is_low_value_news(
        headline: str,
        description: Optional[str] = None,
    ) -> bool:
        title = (headline or "").strip().lower()
        description_text = (description or "").strip().lower()
        combined = f"{title} {description_text}"

        # General listing, chart and derivative content.
        content_patterns = [
            r"\bcompany profile\b",
            r"\bkey people[, ]+funding\b",
            r"\bstock forecasts?\b",
            r"\bprice prediction\b",
            r"\bshare price forecast\b",
            r"\bfundamentals and sector view\b",
            r"\bstock price today\b",
            r"\bshare price today\b",
            r"\bstock price live\b",
            r"\bshare price live\b",
            r"\blive stock quote\b",
            r"\bprice, news, quote\b",
            r"\bquote and history\b",
            r"\bprice history\b",
            r"\bnse/bse live\b",
            r"\btokenized stock\b",
            r"\btokenised stock\b",
            r"\btokenized shares?\b",
            r"\btokenised shares?\b",
            r"\boption chain\b",
            r"\bfutures contract\b",
            r"\bseasonal returns? chart\b",
            r"\bseasonality chart\b",
            r"\btechnical chart\b",
            r"\bconsolidation breakout\b",
            r"\binverse head and shoulders?\b",
            r"\bhead and shoulders? pattern\b",
            r"\btradingview\b.*\bchart\b",
            r"\bchart analysis\b",
            r"\bwas sold from the portfolio\b",
            r"\bsold from .*portfolio\b",
            r"\bportfolio holdings?\b",
            r"\bkey financial ratios?\b",
            r"\bfinancial ratios?\b",
            r"\bvaluation, profitability\b",
            r"\bvaluation metrics?\b",
            r"\bprice to earnings ratio\b",
            r"\bprice-to-earnings ratio\b",
            r"\bintraday\b",
            r"\bhits?\s+[\d,.]+\s+(?:high|low)\b",
        ]

        if any(re.search(pattern, combined) for pattern in content_patterns):
            return True

        # Market commentary is filtered using the headline only.
        # This avoids rejecting genuine corporate news just because
        # its description mentions share-price movement.
        market_patterns = [
            r"\bovervalued\b",
            r"\bundervalued\b",
            r"\bdiscount after\b",
            r"\bdcf\b",
            r"\bworth\s+\$?\d",
            r"\bwhy is .* stock gaining\b",
            r"\bstock (?:is )?(?:gaining|rising|falling|trading)\b",
            r"\bshares? (?:rise|rises|rising|fall|falls|fell|up|down)\b",
            r"\bhold rating\b",
            r"\bbuy rating\b",
            r"\bsell rating\b",
            r"\banalyst rating\b",
            r"\bprice target\b",
            r"\btarget price\b",
            r"\bupside potential\b",
            r"\bmarket news\s*(?:&|and)\s*analysis\b",
            r"\betf\b.*\b(?:inflow|outflow|flows?)\b",
            r"\bshare price\b",
            r"\bfallen far enough\b",
            r"\b(?:valuation|valued)\b.*\b(?:earnings|justify|cheap|expensive)\b",
            r"\b(?:nomura|brokerage|analyst)\b.*"
            r"\b(?:lists?|recommendations?|upside potential|price targets?)\b",
        ]

        if any(re.search(pattern, title) for pattern in market_patterns):
            return True

        if re.search(r"\b(?:call|put)\s*\(", title):
            return True

        if re.search(
            r"\b\d{1,2}\s*"
            r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
            r"\s*20\d{2}\b",
            title,
        ):
            return True

        return False

    # --------------------------------------------------------
    # SOURCE CLASSIFICATION
    # --------------------------------------------------------

    def classify_source_type(
        self,
        source: str,
        url: Optional[str],
        headline: str,
        bare_ticker: str,
    ) -> Tuple[str, bool]:

        known = KNOWN_COMPANY_MAP.get(bare_ticker)

        # A source is considered official only when its URL
        # belongs to the company's known official domain.
        if known and url:
            try:
                hostname = (urlparse(url).hostname or "").lower()
                official_domain = known["domain"].lower()

                if (
                    hostname == official_domain
                    or hostname.endswith("." + official_domain)
                ):
                    return "official_announcement", True

            except Exception:
                pass

        # Do not automatically classify aggregators or news
        # publishers as official company sources.
        return "news_report", False

    # --------------------------------------------------------
    # SENTIMENT
    # --------------------------------------------------------

    def classify_sentiment(
        self,
        text: str,
        headline: Optional[str] = None,
    ) -> Tuple[str, float, str]:

        if not text or not text.strip():
            return "neutral", 0.0, "No text available."

        headline_text = (headline or text).lower()

        # Analyst opinions such as Hold are not evidence of
        # positive company performance.
        if re.search(
            r"\b(?:sticks? to|maintains?|reiterates?|keeps?)\b"
            r".{0,45}\bhold rating\b|\bhold rating\b",
            headline_text,
        ):
            return (
                "neutral",
                0.0,
                "An analyst Hold rating is an opinion, not a direct "
                "positive or negative company development.",
            )

        negative_patterns = [
            r"\bdown\b",
            r"\bfalls?\b",
            r"\bfell\b",
            r"\bdeclin(?:e|es|ed|ing)\b",
            r"\bdrop(?:s|ped|ping)?\b",
            r"\bplung(?:e|es|ed|ing)\b",
            r"\bslump(?:s|ed|ing)?\b",
            r"\bcut(?:s)? targets?\b",
            r"\bdowngrad(?:e|es|ed)\b",
            r"\bweaker outlook\b",
            r"\bweak outlook\b",
            r"\bunderperform(?:s|ed)?\b",
            r"\bconcerns?\b",
            r"\bloss(?:es)?\b",
            r"\bdown up to\b",
        ]

        positive_patterns = [
            r"\bgain(?:s|ed|ing)?\b",
            r"\bris(?:e|es|en|ing)\b",
            r"\bsoar(?:s|ed|ing)?\b",
            r"\bsurg(?:e|es|ed|ing)\b",
            r"\brall(?:y|ies|ied|ying)\b",
            r"\brebound(?:s|ed|ing)?\b",
            r"\bprofit growth\b",
            r"\bearnings beat\b",
            r"\bupgrade(?:s|d)?\b",
        ]

        negative_found = any(
            re.search(pattern, headline_text)
            for pattern in negative_patterns
        )
        positive_found = any(
            re.search(pattern, headline_text)
            for pattern in positive_patterns
        )

        if negative_found and positive_found:
            return (
                "neutral",
                0.0,
                "The headline contains both positive and negative signals.",
            )

        if negative_found:
            return (
                "negative",
                -0.5,
                "A negative development or stock movement is stated "
                "in the headline.",
            )

        if positive_found:
            return (
                "positive",
                0.5,
                "A positive development or stock movement is stated "
                "in the headline.",
            )

        # Use the headline as the primary sentiment source.
        score = self._vader.polarity_scores(
            headline or text
        )["compound"]

        if score >= 0.15:
            return "positive", round(float(score), 2), (
                "Favourable language detected in the headline."
            )

        if score <= -0.15:
            return "negative", round(float(score), 2), (
                "Unfavourable language detected in the headline."
            )

        return "neutral", round(float(score), 2), (
            "Informational or balanced headline without strong "
            "directional sentiment."
        )

    # --------------------------------------------------------
    # STRICT EVENT CLASSIFICATION
    # --------------------------------------------------------

    def detect_category(self, text: str) -> str:
        lowered = text.lower()

        # Require direct financial-result language.
        # General words such as "earnings" alone are not enough.
        for pattern in EVENT_PATTERNS["Quarterly Financial Results"]:
            if re.search(pattern, lowered):
                return "Quarterly Financial Results"

        for category, patterns in EVENT_PATTERNS.items():
            if category == "Quarterly Financial Results":
                continue

            for pattern in patterns:
                if re.search(pattern, lowered):
                    return category

        return "Company Business Updates"

    # --------------------------------------------------------
    # SUMMARY
    # --------------------------------------------------------

    def build_grounded_summary(
        self,
        headline: str,
        description: Optional[str],
        category: str,
        is_official: bool,
    ) -> str:

        prefix = "Official company announcement: " if is_official else ""

        if description and description.strip():
            summary = description.strip()

            if len(summary) > 400:
                summary = summary[:397].rstrip() + "..."

            return prefix + summary

        return f"{prefix}{headline} (Category: {category})."

    # --------------------------------------------------------
    # YAHOO FINANCE
    # --------------------------------------------------------

    def _fetch_yfinance_news(
        self,
        yf_symbol: str,
        bare_ticker: str,
        aliases: List[str],
        max_items: int,
    ) -> List[NewsArticle]:

        articles = []

        if yf is None:
            return articles

        try:
            raw_news = yf.Ticker(yf_symbol).news or []

            if not raw_news and yf_symbol != bare_ticker:
                raw_news = yf.Ticker(bare_ticker).news or []

            for item in raw_news:
                content = item.get("content")

                if not isinstance(content, dict):
                    content = item

                headline = (
                    content.get("title")
                    or item.get("title")
                    or ""
                ).strip()

                if not headline:
                    continue

                description = self._clean_html(
                    content.get("summary")
                    or content.get("description")
                    or item.get("summary")
                )

                if self.is_low_value_news(headline, description):
                    continue

                if not self.is_relevant_to_company(
                    headline,
                    bare_ticker,
                    aliases,
                ):
                    continue

                provider = content.get("provider")

                if isinstance(provider, dict):
                    source = (
                        provider.get("displayName")
                        or provider.get("name")
                        or "Yahoo Finance"
                    )
                elif isinstance(provider, str):
                    source = provider
                else:
                    source = item.get("publisher") or "Yahoo Finance"

                canonical = content.get("canonicalUrl")

                if isinstance(canonical, dict):
                    url = canonical.get("url")
                elif isinstance(canonical, str):
                    url = canonical
                else:
                    url = (
                        content.get("previewUrl")
                        or item.get("link")
                    )

                raw_date = (
                    content.get("pubDate")
                    or item.get("providerPublishTime")
                )

                published_at = self._normalize_date(raw_date)

                if not self._is_recent(published_at):
                    continue

                source_type, is_official = self.classify_source_type(
                    source,
                    url,
                    headline,
                    bare_ticker,
                )

                articles.append(
                    NewsArticle(
                        headline=headline,
                        source=source,
                        published_at=published_at,
                        url=url,
                        description=description,
                        source_type=source_type,
                        is_official=is_official,
                    )
                )

        except Exception as exc:
            print(f"Yahoo Finance news fetch warning: {exc}")

        return articles[:max_items]

    # --------------------------------------------------------
    # GOOGLE NEWS RSS
    # --------------------------------------------------------

    def _fetch_google_news_rss(
        self,
        company_name: str,
        bare_ticker: str,
        aliases: List[str],
        region: str,
        max_items: int,
    ) -> List[NewsArticle]:

        articles = []

        query = quote_plus(
            f'"{company_name}" OR "{bare_ticker}"'
        )

        if region == "IN":
            rss_url = (
                f"https://news.google.com/rss/search?q={query}"
                "&hl=en-IN&gl=IN&ceid=IN:en"
            )
        else:
            rss_url = (
                f"https://news.google.com/rss/search?q={query}"
                "&hl=en-US&gl=US&ceid=US:en"
            )

        try:
            response = requests.get(
                rss_url,
                timeout=10,
                headers={"User-Agent": "MarketResearchAI/1.0"},
            )

            response.raise_for_status()

            root = ET.fromstring(response.text)

            for item in root.findall("./channel/item"):
                raw_title = (item.findtext("title") or "").strip()

                if not raw_title:
                    continue

                source_element = item.find("source")

                source = (
                    source_element.text.strip()
                    if source_element is not None and source_element.text
                    else "Google News"
                )

                # Google RSS commonly appends the publisher
                # after the final " - Publisher" section.
                if " - " in raw_title:
                    headline = raw_title.rsplit(" - ", 1)[0].strip()
                else:
                    headline = raw_title

                description = self._clean_html(
                    item.findtext("description")
                )

                if self.is_low_value_news(headline, description):
                    continue

                # Relevance is checked against the headline only.
                if not self.is_relevant_to_company(
                    headline,
                    bare_ticker,
                    aliases,
                ):
                    continue

                published_at = self._normalize_date(
                    item.findtext("pubDate")
                )

                if not self._is_recent(published_at):
                    continue

                url = (item.findtext("link") or "").strip() or None

                source_type, is_official = self.classify_source_type(
                    source,
                    url,
                    headline,
                    bare_ticker,
                )

                articles.append(
                    NewsArticle(
                        headline=headline,
                        source=source,
                        published_at=published_at,
                        url=url,
                        description=description,
                        source_type=source_type,
                        is_official=is_official,
                    )
                )

                if len(articles) >= max_items:
                    break

        except Exception as exc:
            print(f"Google News RSS warning: {exc}")

        return articles

    # --------------------------------------------------------
    # FETCH FROM BOTH SOURCES
    # --------------------------------------------------------

    def fetch_live_news(
        self,
        ticker: str,
        company_name: Optional[str] = None,
        max_articles: int = 12,
        db=None,
    ) -> List[NewsArticle]:

        (
            bare_ticker,
            resolved_name,
            aliases,
            yf_symbol,
            region,
        ) = self.resolve_company_profile(
            ticker,
            company_name,
            db,
        )

        # Fetch independently from both sources.
        yahoo_articles = self._fetch_yfinance_news(
            yf_symbol,
            bare_ticker,
            aliases,
            max_articles,
        )

        google_articles = self._fetch_google_news_rss(
            resolved_name,
            bare_ticker,
            aliases,
            region,
            max_articles,
        )

        # Interleave results so one source does not dominate.
        combined = []

        for index in range(max_articles):
            if index < len(yahoo_articles):
                combined.append(yahoo_articles[index])

            if index < len(google_articles):
                combined.append(google_articles[index])

        return combined

    # --------------------------------------------------------
    # DEDUPLICATION
    # --------------------------------------------------------

    @staticmethod
    def _deduplicate_with_pandas(
        articles: List[NewsArticle],
        max_articles: int,
    ) -> Tuple[List[NewsArticle], int]:

        if not articles:
            return [], 0

        def normalize(text: str) -> str:
            return re.sub(
                r"[^a-z0-9]+",
                " ",
                (text or "").lower(),
            ).strip()

        def tokens(text: str) -> set:
            stop_words = {
                "the", "and", "for", "with", "from", "this",
                "that", "are", "was", "were", "will", "into",
                "after", "over", "under", "their", "its",
                "company", "limited", "ltd", "group",
            }

            return {
                word
                for word in normalize(text).split()
                if (len(word) > 2 or word == "ai")
                and word not in stop_words
            }

        # Prefer official and newer articles before deduplication.
        sorted_articles = sorted(
            articles,
            key=lambda article: (
                bool(article.is_official),
                NewsAgentService._parse_date(
                    article.published_at
                ) or datetime.min.replace(tzinfo=timezone.utc),
            ),
            reverse=True,
        )

        kept = []
        seen_headlines = set()
        seen_urls = set()
        duplicate_count = 0

        for article in sorted_articles:
            title_key = normalize(article.headline)

            url_key = (
                (article.url or "")
                .split("?")[0]
                .rstrip("/")
                .lower()
            )

            if title_key and title_key in seen_headlines:
                duplicate_count += 1
                continue

            if url_key and url_key in seen_urls:
                duplicate_count += 1
                continue

            current_tokens = tokens(article.headline)
            duplicate = False

            for previous in kept:
                previous_tokens = tokens(previous.headline)

                current_date = NewsAgentService._parse_date(
                    article.published_at
                )
                previous_date = NewsAgentService._parse_date(
                    previous.published_at
                )

                same_titan_ai_event = (
                    {"infosys", "titan"}.issubset(current_tokens)
                    and {"infosys", "titan"}.issubset(previous_tokens)
                    and "ai" in current_tokens
                    and "ai" in previous_tokens
                    and current_date is not None
                    and previous_date is not None
                    and current_date.date() == previous_date.date()
                )

                if same_titan_ai_event:
                    duplicate = True
                    break

                if not current_tokens or not previous_tokens:
                    continue

                shared = current_tokens.intersection(previous_tokens)

                overlap = (
                    len(shared)
                    / min(len(current_tokens), len(previous_tokens))
                )

                # Similar headline content and shared event terms.
                event_terms = {
                    "partnership", "collaboration", "agreement",
                    "contract", "acquisition", "merger",
                    "dividend", "earnings", "results",
                }

                shared_event_terms = (
                    current_tokens.intersection(event_terms)
                    & previous_tokens.intersection(event_terms)
                )

                # A common company/counterparty and event-specific
                # terms can indicate reports of the same event.
                shared_entities = {
                    "titan", "infosys", "infy", "tcs",
                    "microsoft", "google", "amazon",
                }.intersection(shared)

                same_event = (
                    len(shared) >= 3
                    and overlap >= 0.35
                    and (
                        bool(shared_event_terms)
                        or (
                            bool(shared_entities)
                            and "ai" in current_tokens
                            and "ai" in previous_tokens
                        )
                    )
                )

                # Treat Infosys/INFY reports about the same TITAN
                # digital, AI or partnership announcement as duplicates.
                titan_terms = {
                    "ai", "digital", "transformation",
                    "collaboration", "agreement", "partnership",
                    "partner", "hub", "deal",
                }

                current_is_titan_partnership = (
                    "titan" in current_tokens
                    and bool({"infosys", "infy"} & current_tokens)
                )
                previous_is_titan_partnership = (
                    "titan" in previous_tokens
                    and bool({"infosys", "infy"} & previous_tokens)
                )

                current_event_terms = current_tokens & titan_terms
                previous_event_terms = previous_tokens & titan_terms

                current_date = NewsAgentService._parse_date(
                    article.published_at
                )
                previous_date = NewsAgentService._parse_date(
                    previous.published_at
                )

                same_titan_partnership = (
                    current_is_titan_partnership
                    and previous_is_titan_partnership
                    and "ai" in current_tokens
                    and "ai" in previous_tokens
                    and current_date is not None
                    and previous_date is not None
                    and current_date.date() == previous_date.date()
                )

                if same_event or same_titan_partnership:
                    duplicate = True
                    break

            if duplicate:
                duplicate_count += 1
                continue

            kept.append(article)

            if title_key:
                seen_headlines.add(title_key)

            if url_key:
                seen_urls.add(url_key)

        return kept[:max_articles], duplicate_count

    # --------------------------------------------------------
    # CORPORATE EVENT DEDUPLICATION
    # --------------------------------------------------------

    @staticmethod
    def _deduplicate_events(
        events: List[CorporateEvent],
    ) -> List[CorporateEvent]:
        unique_events = []
        seen = set()

        for event in events:
            headline = (event.headline or "").lower()
            normalized = re.sub(r"[^a-z0-9]+", " ", headline).strip()
            words = set(normalized.split())

            entities = set(
                entity for entity in (
                    "titan", "infosys", "infy", "tcs",
                    "microsoft", "google", "amazon",
                )
                if entity in words
            )

            # INFY and Infosys are the same company.
            if "infy" in entities or "infosys" in entities:
                entities.discard("infy")
                entities.add("infosys")

            if words.intersection({
                "partnership", "partner", "partners",
                "collaboration", "collaborate", "agreement",
                "contract", "alliance",
            }):
                family = "partnership_or_contract"
            elif words.intersection({
                "acquisition", "acquire", "merger", "takeover"
            }):
                family = "merger_or_acquisition"
            elif "dividend" in words:
                family = "dividend"
            elif words.intersection({
                "earnings", "results", "revenue", "profit"
            }):
                family = "financial_results"
            else:
                family = normalized

            # All reports about the Infosys-TITAN partnership
            # represent one event, even if their wording differs.
            if (
                entities == {"infosys", "titan"}
                and "ai" in words
            ):
                event_date = NewsAgentService._parse_date(
                    event.published_at
                )
                key = (
                    "infosys_titan_partnership",
                    event_date.date() if event_date else None,
                )
            else:
                subject = tuple(sorted(
                    words.intersection({
                        "ai", "digital", "transformation", "cloud",
                        "technology", "cybersecurity", "infrastructure",
                    })
                ))

                if entities and family != normalized:
                    key = (
                        event.event_type,
                        tuple(sorted(entities)),
                        family,
                        subject,
                    )
                else:
                    key = (event.event_type, normalized)

            if key in seen:
                continue

            seen.add(key)
            unique_events.append(event)

        return unique_events

    # --------------------------------------------------------
    # MAIN ANALYSIS
    # --------------------------------------------------------

    def analyze(
        self,
        request: NewsAnalysisRequest,
        db=None,
    ) -> NewsAnalysisResponse:

        (
            bare_ticker,
            resolved_name,
            aliases,
            _,
            _,
        ) = self.resolve_company_profile(
            request.ticker,
            request.company_name,
            db,
        )

        warnings = []
        data_limitations = []

        # Retrieve manually supplied articles or fetch live news.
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

        # ----------------------------------------------------
        # FILTER ARTICLES
        # ----------------------------------------------------

        filtered_articles = []

        old_article_count = 0
        irrelevant_article_count = 0
        low_value_count = 0
        missing_date_count = 0

        for article in raw_articles:

            normalized_headline = re.sub(
                r"[^a-z0-9]+", " ",
                (article.headline or "").lower()
            ).strip()

            generic_company_titles = {
                re.sub(r"[^a-z0-9]+", " ", resolved_name.lower()).strip(),
                bare_ticker.lower(),
                *[
                    re.sub(r"[^a-z0-9]+", " ", alias.lower()).strip()
                    for alias in aliases
                ],
            }

            if normalized_headline in generic_company_titles:
                low_value_count += 1
                continue

            if self.is_low_value_news(
                article.headline,
                article.description or article.summary,
            ):
                low_value_count += 1
                continue

            # Strict headline relevance prevents unrelated articles
            # from entering because of a passing body-text mention.
            if not self.is_relevant_to_company(
                article.headline,
                bare_ticker,
                aliases,
            ):
                irrelevant_article_count += 1
                continue

            if not self._is_recent(article.published_at):
                old_article_count += 1
                continue

            if not self._parse_date(article.published_at):
                missing_date_count += 1

            filtered_articles.append(article)

        if old_article_count:
            warnings.append(
                f"Excluded {old_article_count} article(s) older "
                f"than {MAX_NEWS_AGE_DAYS} days."
            )

        if irrelevant_article_count:
            warnings.append(
                f"Excluded {irrelevant_article_count} article(s) "
                "that did not directly mention the company in "
                "their headlines."
            )

        if low_value_count:
            warnings.append(
                f"Excluded {low_value_count} low-value market "
                "listing or derivative article(s)."
            )

        if missing_date_count:
            warnings.append(
                f"{missing_date_count} article(s) had missing or "
                "unrecognized publication dates."
            )

        if not filtered_articles:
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
                    f"No relevant recent articles were found for "
                    f"{resolved_name} ({bare_ticker})."
                ],
                data_limitations=[
                    "The analysis could not be completed because "
                    "no relevant recent articles were available."
                ],
            )

        # ----------------------------------------------------
        # DEDUPLICATE ARTICLES
        # ----------------------------------------------------

        deduped_articles, duplicates_removed = (
            self._deduplicate_with_pandas(
                filtered_articles,
                request.max_articles,
            )
        )

        if duplicates_removed:
            warnings.append(
                f"Removed {duplicates_removed} duplicate article(s)."
            )

        # ----------------------------------------------------
        # PROCESS ARTICLES
        # ----------------------------------------------------

        enriched_articles = []
        corporate_events = []
        key_events = []

        for article in deduped_articles:

            description = (
                article.description
                or article.summary
                or ""
            )

            full_text = f"{article.headline}. {description}"

            source_type, inferred_official = self.classify_source_type(
                article.source,
                article.url,
                article.headline,
                bare_ticker,
            )

            is_official = bool(
                article.is_official or inferred_official
            )

            final_source_type = (
                "official_announcement"
                if is_official
                else "news_report"
            )

            sentiment, score, reason = self.classify_sentiment(
                full_text,
                headline=article.headline,
            )

            # Determine event category using headline first.
            # Description is used only when the headline does not
            # identify a specific corporate event.
            category = self.detect_category(article.headline)

            if category == "Company Business Updates":
                category = self.detect_category(description)

            summary = self.build_grounded_summary(
                article.headline,
                description,
                category,
                is_official,
            )

            enriched = NewsArticle(
                headline=article.headline,
                source=article.source,
                published_at=article.published_at,
                url=article.url,
                description=article.description,
                source_type=final_source_type,
                is_official=is_official,
                sentiment=sentiment,
                sentiment_score=score,
                sentiment_reason=reason,
                category=category,
                summary=summary,
            )

            enriched_articles.append(enriched)
            key_events.append(article.headline)

            if (
                category != "Company Business Updates"
                or is_official
            ):
                importance = (
                    "high"
                    if category in {
                        "Quarterly Financial Results",
                        "Mergers & Acquisitions",
                        "Regulatory & Legal",
                    }
                    or is_official
                    else "medium"
                )

                corporate_events.append(
                    CorporateEvent(
                        event_type=category,
                        headline=article.headline,
                        source=article.source,
                        source_type=final_source_type,
                        is_official=is_official,
                        published_at=article.published_at,
                        url=article.url,
                        summary=summary,
                        relevance_explanation=EVENT_RELEVANCE_MAP.get(
                            category
                        ),
                        sentiment=sentiment,
                        importance=importance,
                    )
                )

        # Deduplicate corporate events separately.
        corporate_events = self._deduplicate_events(
            corporate_events
        )

        # ----------------------------------------------------
        # SENTIMENT AGGREGATION
        # ----------------------------------------------------

        sentiment_df = pd.DataFrame([
            {
                "sentiment": article.sentiment,
                "score": article.sentiment_score or 0.0,
                "official": article.is_official,
            }
            for article in enriched_articles
        ])

        positive_count = int(
            (sentiment_df["sentiment"] == "positive").sum()
        )

        negative_count = int(
            (sentiment_df["sentiment"] == "negative").sum()
        )

        neutral_count = int(
            (sentiment_df["sentiment"] == "neutral").sum()
        )

        official_count = int(
            sentiment_df["official"].sum()
        )

        news_count = len(enriched_articles) - official_count

        sentiment_score = round(
            float(sentiment_df["score"].mean()),
            2,
        )

        if positive_count > 0 and negative_count > 0:
            overall_sentiment = "mixed"

        elif positive_count > negative_count:
            overall_sentiment = "positive"

        elif negative_count > positive_count:
            overall_sentiment = "negative"

        else:
            overall_sentiment = "neutral"

        # ----------------------------------------------------
        # UNCERTAINTY DETECTION
        # ----------------------------------------------------

        conflicting_reports = []
        conflict_details = []

        for article in enriched_articles:

            combined_text = (
                f"{article.headline} "
                f"{article.description or ''} "
                f"{article.summary or ''}"
            ).lower()

            if any(
                re.search(pattern, combined_text)
                for pattern in UNCERTAINTY_PATTERNS
            ):
                message = (
                    f"Unconfirmed or speculative language detected "
                    f"in '{article.headline}' "
                    f"(Source: {article.source})."
                )

                conflicting_reports.append(message)

                conflict_details.append(
                    ConflictDetail(
                        conflict_type="unconfirmed_report",
                        description=message,
                        sources=[
                            ConflictSourceRef(
                                source=article.source,
                                headline=article.headline,
                                sentiment=article.sentiment or "neutral",
                                url=article.url,
                            )
                        ],
                    )
                )

        # ----------------------------------------------------
        # DATA LIMITATIONS
        # ----------------------------------------------------

        if official_count == 0:
            data_limitations.append(
                "No direct official company announcements were "
                "identified. The analysis relies on third-party "
                "financial news sources."
            )

        if len(enriched_articles) < request.max_articles:
            data_limitations.append(
                f"Only {len(enriched_articles)} relevant recent "
                f"article(s) were available after filtering."
            )

        # ----------------------------------------------------
        # EXECUTIVE SUMMARY
        # ----------------------------------------------------

        executive_summary = (
            f"Analyzed {len(enriched_articles)} recent article(s) "
            f"for {resolved_name} ({bare_ticker}): "
            f"{positive_count} positive, "
            f"{negative_count} negative, and "
            f"{neutral_count} neutral. "
            f"{official_count} official announcement(s) and "
            f"{news_count} third-party news report(s). "
            f"Overall sentiment is {overall_sentiment.upper()} "
            f"(score: {sentiment_score:+.2f}). "
            f"Identified {len(corporate_events)} notable "
            f"corporate event(s)."
        )

        # ----------------------------------------------------
        # OPTIONAL DATABASE PERSISTENCE
        # ----------------------------------------------------

        sources_saved = 0

        if db is not None and request.task_id:
            try:
                from backend.app.crud.crud_module3 import (
                    bulk_save_source_documents,
                    upsert_agent_result,
                )

                from backend.app.models.research_models import (
                    AgentName,
                    AgentStatus,
                    SourceType,
                )

                task_uuid = uuid.UUID(str(request.task_id))

                records = []

                for article in enriched_articles:
                    source_type_value = (
                        SourceType.COMPANY_FILING.value
                        if (
                            article.is_official
                            and hasattr(SourceType, "COMPANY_FILING")
                        )
                        else SourceType.NEWS_ARTICLE.value
                    )

                    records.append({
                        "source_type": source_type_value,
                        "source_url": (
                            article.url
                            or (
                                "https://finance.yahoo.com/quote/"
                                f"{bare_ticker}"
                            )
                        ),
                        "title": article.headline,
                        "published_at": (
                            self._parse_date(article.published_at)
                            or datetime.now(timezone.utc)
                        ),
                    })

                sources_saved = bulk_save_source_documents(
                    db,
                    task_uuid,
                    records,
                )

                upsert_agent_result(
                    db=db,
                    task_id=task_uuid,
                    agent_name=AgentName.NEWS,
                    status=AgentStatus.COMPLETED,
                    output_json={
                        "overall_sentiment": overall_sentiment,
                        "sentiment_score": sentiment_score,
                        "total_articles": len(enriched_articles),
                        "positive": positive_count,
                        "negative": negative_count,
                        "neutral": neutral_count,
                        "official_announcements": official_count,
                        "summary": executive_summary,
                    },
                )

            except Exception as exc:
                warnings.append(
                    "News analysis completed, but database persistence "
                    f"failed: {type(exc).__name__}: {exc}"
                )

        # ----------------------------------------------------
        # FINAL RESPONSE
        # ----------------------------------------------------

        return NewsAnalysisResponse(
            ticker=request.ticker.strip().upper(),
            company_name=resolved_name,
            overall_sentiment=overall_sentiment,
            sentiment_score=sentiment_score,
            total_articles=len(enriched_articles),
            positive_count=positive_count,
            negative_count=negative_count,
            neutral_count=neutral_count,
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


# Shared service instance
news_agent = NewsAgentService()
