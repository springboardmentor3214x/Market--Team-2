
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "../services/api";
import "./ResearchHistory.css";

function ResearchHistory() {
  const navigate = useNavigate();

  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [searchTerm, setSearchTerm] = useState("");

  const fetchHistory = async () => {
    try {
      setLoading(true);
      setError("");

      const response = await api.get("/research-history");
      setHistory(Array.isArray(response.data) ? response.data : []);
    } catch (error) {
      console.error("Error fetching research history:", error);
      setError("Unable to load research history. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchHistory();
  }, []);

  const filteredHistory = useMemo(() => {
    const term = searchTerm.trim().toLowerCase();

    if (!term) return history;

    return history.filter(
      (item) =>
        item.company_name?.toLowerCase().includes(term) ||
        item.stock_symbol?.toLowerCase().includes(term)
    );
  }, [history, searchTerm]);

  const formatDate = (date) => {
    if (!date) return "Date unavailable";

    const parsedDate = new Date(date);

    if (Number.isNaN(parsedDate.getTime())) {
      return "Date unavailable";
    }

    return parsedDate.toLocaleString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  return (
    <div className="history-page">
      <header className="history-topbar">
        <div className="history-brand">
          <div className="history-brand-icon">M</div>
          <span>Market Research AI</span>
        </div>

        <button
          className="history-back-button"
          onClick={() => navigate("/dashboard")}
        >
          ← Dashboard
        </button>
      </header>

      <main className="history-main">
        <section className="history-hero">
          <div>
            <span className="history-eyebrow">YOUR WORKSPACE</span>
            <h1>Research History</h1>
            <p>
              Keep track of the companies you have researched and
              revisit your research activity.
            </p>
          </div>

          <div className="history-hero-icon">↗</div>
        </section>

        <section className="history-stats">
          <div className="history-stat-card">
            <div className="history-stat-icon">▤</div>
            <div>
              <span>Total Research Records</span>
              <h2>{history.length}</h2>
            </div>
          </div>

          <div className="history-stat-card">
            <div className="history-stat-icon">⌕</div>
            <div>
              <span>Matching Records</span>
              <h2>{filteredHistory.length}</h2>
            </div>
          </div>
        </section>

        <section className="history-content">
          <div className="history-section-heading">
            <div>
              <h2>Previous Research</h2>
              <p>Browse your saved research activity.</p>
            </div>

            <button
              className="history-refresh-button"
              onClick={fetchHistory}
              disabled={loading}
            >
              ↻ {loading ? "Loading..." : "Refresh"}
            </button>
          </div>

          {!loading && !error && history.length > 0 && (
            <div className="history-search">
              <span>⌕</span>
              <input
                type="text"
                placeholder="Search by company name or stock symbol..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>
          )}

          {loading ? (
            <div className="history-state">
              <div className="history-spinner"></div>
              <h3>Loading your research...</h3>
              <p>Please wait while we retrieve your records.</p>
            </div>
          ) : error ? (
            <div className="history-state">
              <div className="history-state-icon">!</div>
              <h3>Something went wrong</h3>
              <p>{error}</p>
              <button onClick={fetchHistory}>Try Again</button>
            </div>
          ) : history.length === 0 ? (
            <div className="history-state">
              <div className="history-state-icon">▤</div>
              <h3>No Research History Yet</h3>
              <p>
                Your researched companies will appear here when
                research records are available.
              </p>
              <button onClick={() => navigate("/stock-research")}>
                Start Researching →
              </button>
            </div>
          ) : filteredHistory.length === 0 ? (
            <div className="history-state">
              <div className="history-state-icon">⌕</div>
              <h3>No Matching Records</h3>
              <p>Try another company name or stock symbol.</p>
              <button onClick={() => setSearchTerm("")}>
                Clear Search
              </button>
            </div>
          ) : (
            <div className="history-list">
              {filteredHistory.map((item) => (
                <article className="history-item" key={item.id}>
                  <div className="history-company-icon">
                    {item.stock_symbol?.charAt(0)?.toUpperCase() || "S"}
                  </div>

                  <div className="history-company-details">
                    <h3>{item.company_name || "Unknown Company"}</h3>
                    <span className="history-symbol">
                      {item.stock_symbol || "Symbol unavailable"}
                    </span>
                  </div>

                  <div className="history-record-status">
                    <span className="history-status-dot"></span>
                    Research Record
                  </div>

                  <div className="history-date">
                    <span>RESEARCH DATE</span>
                    <p>{formatDate(item.created_at)}</p>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <footer className="history-footer">
          <span>Market Research AI</span>
          <span>Your research activity, organized in one place.</span>
        </footer>
      </main>
    </div>
  );
}

export default ResearchHistory;
