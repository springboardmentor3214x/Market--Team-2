import { useState, useEffect } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import api from "../services/api";
import "./NewsAnalysis.css";

const POPULAR_STOCKS = [
  { symbol: "INFY", name: "Infosys Limited" },
  { symbol: "TCS", name: "Tata Consultancy Services" },
  { symbol: "RELIANCE", name: "Reliance Industries" },
  { symbol: "AAPL", name: "Apple Inc." },
  { symbol: "IBM", name: "IBM" },
];

function NewsAnalysis() {
  const navigate = useNavigate();
  const location = useLocation();
  const searchParams = new URLSearchParams(location.search);
  const initialTicker = searchParams.get("ticker") || "";

  const [query, setQuery] = useState(initialTicker);
  const [companyName, setCompanyName] = useState("");
  const [newsData, setNewsData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [sentimentFilter, setSentimentFilter] = useState("all");

  const fetchNewsAnalysis = async (tickerValue, optionalName = "") => {
    const cleanTicker = tickerValue.trim().toUpperCase();
    if (!cleanTicker) {
      setError("Please enter a stock symbol or select a company below.");
      return;
    }

    setLoading(true);
    setError("");
    setSentimentFilter("all");

    try {
      const params = optionalName ? { company_name: optionalName } : {};
      const res = await api.get(`/analysis/news/${encodeURIComponent(cleanTicker)}`, { params });
      setNewsData(res.data);
    } catch (err) {
      setError(
        err?.response?.data?.detail ||
          "Unable to retrieve news & sentiment analysis right now. Please ensure the backend server is running."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (initialTicker) {
      fetchNewsAnalysis(initialTicker);
    }
  }, [initialTicker]);

  const handleSubmit = (e) => {
    e.preventDefault();
    fetchNewsAnalysis(query, companyName);
  };

  const handleQuickSelect = (stock) => {
    setQuery(stock.symbol);
    setCompanyName(stock.name);
    fetchNewsAnalysis(stock.symbol, stock.name);
  };

  const filteredArticles = (newsData?.articles || []).filter((art) =>
    sentimentFilter === "all" ? true : art.sentiment === sentimentFilter
  );

  const getSentimentClass = (sentiment) => {
    if (sentiment === "positive") return "badge-positive";
    if (sentiment === "negative") return "badge-negative";
    if (sentiment === "mixed") return "badge-mixed";
    if (sentiment === "insufficient_data") return "badge-insufficient";
    return "badge-neutral";
  };

  return (
    <div className="news-page">
      <header className="news-topbar">
        <button className="news-back" onClick={() => navigate("/dashboard")}>
          ← Back to Dashboard
        </button>

        <div className="news-brand">
          <div className="news-brand-mark">M</div>
          <span>Market Research AI</span>
        </div>

        <span className="news-workspace-label">Module 5 · News & Sentiment Agent</span>
      </header>

      <main className="news-main">
        <section className="news-search-card">
          <div>
            <span className="news-eyebrow">NEWS INTELLIGENCE & SENTIMENT</span>
            <h1>Financial News & Company Announcements</h1>
            <p>
              Collect recent financial news and official company announcements, review grounded event
              summaries, and inspect contextual sentiment with original source links.
            </p>
          </div>

          <form className="news-search-form" onSubmit={handleSubmit}>
            <input
              type="text"
              placeholder="Stock symbol (e.g. INFY, TCS, AAPL)"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <input
              type="text"
              placeholder="Company name (optional, e.g. Infosys)"
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
            />
            <button type="submit" disabled={loading}>
              {loading ? "Analyzing..." : "Analyze News"}
            </button>
          </form>

          <div className="news-quick-chips">
            <span>Popular:</span>
            {POPULAR_STOCKS.map((stock) => (
              <button
                key={stock.symbol}
                type="button"
                className="news-chip"
                onClick={() => handleQuickSelect(stock)}
              >
                {stock.symbol} · {stock.name}
              </button>
            ))}
          </div>

          {error && <div className="news-error-banner">{error}</div>}
        </section>

        {loading && (
          <section className="news-loading-card">
            <div className="news-spinner" />
            <p>Retrieving financial news, verifying company relevance, and classifying sentiment...</p>
          </section>
        )}

        {!loading && newsData && (
          <>
            <section className="news-overview-card">
              <div className="news-overview-header">
                <div>
                  <span className="news-eyebrow">COMPANY SENTIMENT OVERVIEW</span>
                  <h2>
                    {newsData.company_name || newsData.ticker} ({newsData.ticker})
                  </h2>
                </div>

                <div className="news-overall-pill-wrap">
                  <span className={`news-sentiment-pill ${getSentimentClass(newsData.overall_sentiment)}`}>
                    {newsData.overall_sentiment.replace("_", " ").toUpperCase()}
                  </span>
                  <span className="news-score-text">
                    Score: {newsData.sentiment_score > 0 ? `+${newsData.sentiment_score}` : newsData.sentiment_score}
                  </span>
                </div>
              </div>

              <div className="news-metrics-grid">
                <div className="news-metric-box">
                  <span>Total Articles</span>
                  <strong>{newsData.total_articles}</strong>
                </div>
                <div className="news-metric-box">
                  <span>Positive</span>
                  <strong className="text-positive">{newsData.positive_count}</strong>
                </div>
                <div className="news-metric-box">
                  <span>Negative</span>
                  <strong className="text-negative">{newsData.negative_count}</strong>
                </div>
                <div className="news-metric-box">
                  <span>Neutral</span>
                  <strong>{newsData.neutral_count}</strong>
                </div>
                <div className="news-metric-box">
                  <span>Official Announcements</span>
                  <strong>{newsData.official_announcements_count}</strong>
                </div>
                <div className="news-metric-box">
                  <span>News Reports</span>
                  <strong>{newsData.news_reports_count}</strong>
                </div>
              </div>

              {newsData.summary && (
                <div className="news-summary-box">
                  <span className="news-ai-label">AI-Generated Summary (Grounded in Retrieved Sources)</span>
                  <p>{newsData.summary}</p>
                </div>
              )}

              {newsData.warnings?.length > 0 && (
                <div className="news-info-list">
                  {newsData.warnings.map((w, idx) => (
                    <p key={idx} className="news-warning-item">⚠ {w}</p>
                  ))}
                </div>
              )}

              {newsData.data_limitations?.length > 0 && (
                <div className="news-info-list">
                  {newsData.data_limitations.map((d, idx) => (
                    <p key={idx} className="news-limitation-item">ℹ {d}</p>
                  ))}
                </div>
              )}

              <p className="news-disclaimer">{newsData.disclaimer}</p>
            </section>

            {newsData.conflict_details?.length > 0 && (
              <section className="news-section-card news-conflict-card">
                <span className="news-eyebrow">CONFLICTING REPORTS & UNCERTAINTY</span>
                <h3>Divergent or Unconfirmed Information</h3>
                <div className="news-conflict-list">
                  {newsData.conflict_details.map((conflict, idx) => (
                    <div key={idx} className="news-conflict-item">
                      <p className="news-conflict-desc">{conflict.description}</p>
                      {conflict.sources?.length > 0 && (
                        <ul className="news-conflict-sources">
                          {conflict.sources.map((src, sIdx) => (
                            <li key={sIdx}>
                              <span className={`news-mini-badge ${getSentimentClass(src.sentiment)}`}>
                                {src.sentiment}
                              </span>
                              <strong>{src.source}:</strong> {src.headline}{" "}
                              {src.url && (
                                <a href={src.url} target="_blank" rel="noopener noreferrer">
                                  Source ↗
                                </a>
                              )}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}

            {newsData.corporate_events?.length > 0 && (
              <section className="news-section-card">
                <span className="news-eyebrow">CORPORATE EVENTS</span>
                <h3>Important Corporate Events Identified ({newsData.corporate_events.length})</h3>
                <div className="news-events-grid">
                  {newsData.corporate_events.map((ev, idx) => (
                    <div key={idx} className="news-event-card">
                      <div className="news-event-top">
                        <span className="news-event-type">{ev.event_type}</span>
                        <span className={`news-source-tag ${ev.is_official ? "tag-official" : "tag-report"}`}>
                          {ev.is_official ? "Official Announcement" : "News Report"}
                        </span>
                      </div>
                      <h4>{ev.headline}</h4>
                      {ev.summary && <p className="news-event-summary">{ev.summary}</p>}
                      {ev.relevance_explanation && (
                        <p className="news-event-relevance">
                          <strong>Relevance:</strong> {ev.relevance_explanation}
                        </p>
                      )}
                      <div className="news-event-footer">
                        <span>{ev.source} · {ev.published_at}</span>
                        {ev.url && (
                          <a href={ev.url} target="_blank" rel="noopener noreferrer">
                            Original Source ↗
                          </a>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            <section className="news-section-card">
              <div className="news-feed-header">
                <div>
                  <span className="news-eyebrow">VERIFIED FEED</span>
                  <h3>Collected News & Announcements ({filteredArticles.length})</h3>
                </div>

                <div className="news-filter-tabs">
                  {["all", "positive", "negative", "neutral"].map((tab) => (
                    <button
                      key={tab}
                      type="button"
                      className={sentimentFilter === tab ? "active" : ""}
                      onClick={() => setSentimentFilter(tab)}
                    >
                      {tab.charAt(0).toUpperCase() + tab.slice(1)}
                    </button>
                  ))}
                </div>
              </div>

              {filteredArticles.length === 0 ? (
                <p className="news-empty-msg">No articles match the selected sentiment filter.</p>
              ) : (
                <div className="news-articles-list">
                  {filteredArticles.map((art, idx) => (
                    <article key={idx} className="news-article-card">
                      <div className="news-article-top">
                        <div className="news-article-badges">
                          <span className={`news-mini-badge ${getSentimentClass(art.sentiment)}`}>
                            {(art.sentiment || "neutral").toUpperCase()}
                            {art.sentiment_score !== null && art.sentiment_score !== undefined
                              ? ` (${art.sentiment_score > 0 ? `+${art.sentiment_score}` : art.sentiment_score})`
                              : ""}
                          </span>
                          <span className={`news-source-tag ${art.is_official ? "tag-official" : "tag-report"}`}>
                            {art.is_official ? "Official Announcement" : "News Report"}
                          </span>
                          {art.category && <span className="news-category-tag">{art.category}</span>}
                        </div>
                        <span className="news-date">{art.published_at}</span>
                      </div>

                      <h4>
                        {art.url ? (
                          <a href={art.url} target="_blank" rel="noopener noreferrer">
                            {art.headline}
                          </a>
                        ) : (
                          art.headline
                        )}
                      </h4>

                      {art.summary && <p className="news-article-summary">{art.summary}</p>}
                      {art.sentiment_reason && (
                        <p className="news-sentiment-reason">{art.sentiment_reason}</p>
                      )}

                      <div className="news-article-footer">
                        <span>Source: <strong>{art.source}</strong></span>
                        {art.url && (
                          <a href={art.url} target="_blank" rel="noopener noreferrer">
                            Read Original Source ↗
                          </a>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          </>
        )}

        {!loading && !newsData && (
          <section className="news-empty-state">
            <div className="news-empty-icon">📰</div>
            <h2>Analyze Company News & Sentiment</h2>
            <p>
              Enter a stock symbol (such as <strong>INFY</strong> or <strong>AAPL</strong>) above to
              collect financial news, separate official announcements from media reports, and inspect
              contextual sentiment.
            </p>
          </section>
        )}
      </main>
    </div>
  );
}

export default NewsAnalysis;
