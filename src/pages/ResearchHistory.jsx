
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, RefreshCw, Search, History, TrendingUp, CheckCircle2, Clock3, AlertCircle, BarChart3 } from "lucide-react";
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

      const [historyResult, tasksResult] = await Promise.allSettled([
        api.get("/research-history"),
        api.get("/supervisor/tasks", { params: { limit: 100 } }),
      ]);

      const savedRecords =
        historyResult.status === "fulfilled" &&
        Array.isArray(historyResult.value.data)
          ? historyResult.value.data
          : [];

      const supervisorTasks =
        tasksResult.status === "fulfilled" &&
        Array.isArray(tasksResult.value.data)
          ? tasksResult.value.data
          : [];

      if (
        historyResult.status === "rejected" &&
        tasksResult.status === "rejected"
      ) {
        throw new Error("Unable to retrieve research records.");
      }

      const formattedTasks = supervisorTasks.map((task) => ({
        id: `task-${task.task_id}`,
        task_id: task.task_id,
        company_name: task.ticker_symbol || "Unknown Company",
        stock_symbol: task.ticker_symbol || "",
        created_at: task.created_at,
        market: task.market,
        requested_period: task.requested_period,
        status: task.status,
        source: "supervisor",
      }));

      const formattedHistory = savedRecords.map((item) => ({
        ...item,
        source: "history",
      }));

      const combinedRecords = [
        ...formattedTasks,
        ...formattedHistory,
      ];

      combinedRecords.sort(
        (a, b) =>
          new Date(b.created_at || 0).getTime() -
          new Date(a.created_at || 0).getTime()
      );

      setHistory(combinedRecords);
    } catch (err) {
      console.error("Error fetching research history:", err);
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
        item.stock_symbol?.toLowerCase().includes(term) ||
        item.market?.toLowerCase().includes(term)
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

  const getStatus = (item) => {
    if (item.source !== "supervisor") {
      return { label: "Research Record", type: "completed" };
    }

    const status = (item.status || "").toUpperCase();

    if (status === "COMPLETED") {
      return { label: "Completed", type: "completed" };
    }

    if (status === "RUNNING") {
      return { label: "In Progress", type: "running" };
    }

    if (status === "PENDING") {
      return { label: "Pending", type: "pending" };
    }

    if (status === "FAILED") {
      return { label: "Failed", type: "failed" };
    }

    if (status === "PARTIAL") {
      return { label: "Partially Completed", type: "partial" };
    }

    return { label: item.status || "Research Task", type: "pending" };
  };

  const completedCount = history.filter(
    (item) =>
      item.source === "supervisor" &&
      item.status?.toUpperCase() === "COMPLETED"
  ).length;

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
          <ArrowLeft size={16} />
          Dashboard
        </button>
      </header>

      <main className="history-main">
        <section className="history-hero">
          <div className="history-hero-content">
            <span className="history-eyebrow">
              YOUR WORKSPACE / ACTIVITY
            </span>

            <h1>Research History</h1>

            <p>
              Keep track of the companies you have researched,
              monitor completed analysis and revisit your activity.
            </p>

            <div className="history-hero-meta">
              <span><History size={15} /> Research activity</span>
              <span><BarChart3 size={15} /> Market insights</span>
            </div>
          </div>

          <div className="history-hero-visual">
            <div className="history-visual-circle">
              <TrendingUp size={48} />
            </div>
            <span className="history-visual-dot dot-one"></span>
            <span className="history-visual-dot dot-two"></span>
          </div>
        </section>

        <section className="history-stats">
          <div className="history-stat-card">
            <div className="history-stat-icon blue">
              <History size={22} />
            </div>
            <div>
              <span>Total Research Records</span>
              <h2>{history.length}</h2>
              <small>All your research activity</small>
            </div>
          </div>

          <div className="history-stat-card">
            <div className="history-stat-icon green">
              <CheckCircle2 size={22} />
            </div>
            <div>
              <span>Completed Research</span>
              <h2>{completedCount}</h2>
              <small>Successfully completed tasks</small>
            </div>
          </div>
        </section>

        <section className="history-content">
          <div className="history-section-heading">
            <div>
              <span className="history-section-label">YOUR ACTIVITY</span>
              <h2>Previous Research</h2>
              <p>Browse and search your saved research activity.</p>
            </div>

            <button
              className="history-refresh-button"
              onClick={fetchHistory}
              disabled={loading}
            >
              <RefreshCw
                size={16}
                className={loading ? "history-refresh-spin" : ""}
              />
              {loading ? "Refreshing..." : "Refresh"}
            </button>
          </div>

          {!loading && !error && history.length > 0 && (
            <div className="history-search">
              <Search size={19} />
              <input
                type="text"
                placeholder="Search by company name, symbol or market..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
              {searchTerm && (
                <button
                  className="history-clear-search"
                  onClick={() => setSearchTerm("")}
                >
                  Clear
                </button>
              )}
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
              <div className="history-state-icon error">
                <AlertCircle size={26} />
              </div>
              <h3>Something went wrong</h3>
              <p>{error}</p>
              <button onClick={fetchHistory}>Try Again</button>
            </div>
          ) : history.length === 0 ? (
            <div className="history-state">
              <div className="history-state-icon">
                <History size={27} />
              </div>
              <h3>No Research History Yet</h3>
              <p>
                Your researched companies will appear here when
                research records are available.
              </p>
              <button onClick={() => navigate("/stock-research")}>
                Start Researching <ArrowRight size={16} />
              </button>
            </div>
          ) : filteredHistory.length === 0 ? (
            <div className="history-state">
              <div className="history-state-icon">
                <Search size={26} />
              </div>
              <h3>No Matching Records</h3>
              <p>Try another company name or stock symbol.</p>
              <button onClick={() => setSearchTerm("")}>
                Clear Search
              </button>
            </div>
          ) : (
            <div className="history-list">
              {filteredHistory.map((item) => {
                const status = getStatus(item);

                return (
                  <article className="history-item" key={item.id}>
                    <div className="history-company-icon">
                      {item.stock_symbol?.charAt(0)?.toUpperCase() || "S"}
                    </div>

                    <div className="history-company-details">
                      <h3>{item.company_name || "Unknown Company"}</h3>
                      <div className="history-company-meta">
                        <span>{item.stock_symbol || "Symbol unavailable"}</span>
                        {item.market && <span>{item.market}</span>}
                        {item.requested_period && (
                          <span>{item.requested_period}</span>
                        )}
                      </div>
                    </div>

                    <div className={`history-record-status ${status.type}`}>
                      {status.type === "completed" ? (
                        <CheckCircle2 size={14} />
                      ) : status.type === "running" ? (
                        <Clock3 size={14} />
                      ) : (
                        <AlertCircle size={14} />
                      )}
                      {status.label}
                    </div>

                    <div className="history-date">
                      <span>RESEARCH DATE</span>
                      <p>{formatDate(item.created_at)}</p>
                    </div>

                    {item.source === "supervisor" &&
                      item.task_id &&
                      ["COMPLETED", "PARTIAL"].includes(
                        String(item.status || "").toUpperCase()
                      ) && (
                        <button
                          type="button"
                          className="history-open-report"
                          onClick={() =>
                            navigate(
                              `/reports?task_id=${encodeURIComponent(
                                item.task_id
                              )}`
                            )
                          }
                        >
                          Open Report <ArrowRight size={14} />
                        </button>
                      )}
                  </article>
                );
              })}
            </div>
          )}

          {!loading && !error && history.length > 0 && (
            <div className="history-bottom-note">
              <History size={15} />
              Showing {filteredHistory.length} of {history.length} research records
            </div>
          )}
        </section>

        <footer className="history-footer">
          <span>© Market Research AI</span>
          <span>Your research activity, organized in one place.</span>
        </footer>
      </main>
    </div>
  );
}

export default ResearchHistory;
