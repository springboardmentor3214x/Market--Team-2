
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import api from "../services/api";
import "./Dashboard.css";

const dashboardItems = [
  {
    title: "Full Market Research",
    description:
      "Run all four AI agents through the LangGraph Supervisor and review one consolidated report.",
    icon: "🤖",
    category: "AI SUPERVISOR",
    path: "/supervisor-research",
    color: "teal",
  },
  {
    title: "Research Reports",
    description:
      "View complete equity research reports with charts, conflicts, citations, and PDF/Markdown export.",
    icon: "📄",
    category: "REPORTS",
    path: "/reports",
    color: "blue",
  },
  {
    title: "Stock Research",
    description:
      "Search stocks and explore historical prices, company profiles, and financial statements.",
    icon: "📈",
    category: "RESEARCH",
    path: "/stock-research",
    color: "teal",
  },
  {
    title: "Technical Analysis",
    description:
      "Study market trends using SMA, EMA, RSI, MACD, and historical volatility.",
    icon: "📊",
    category: "ANALYSIS",
    path: "/technical-analysis",
    color: "blue",
  },
  {
    title: "Fundamental Analysis",
    description:
      "Evaluate revenue, profitability margins, debt stability, P/E, P/B, and ROE ratios.",
    icon: "🧮",
    category: "FUNDAMENTALS",
    path: "/fundamental-analysis",
    color: "purple",
  },
  {
    title: "News & Sentiment",
    description:
      "Collect financial news and official announcements with contextual sentiment and event summaries.",
    icon: "📰",
    category: "INTELLIGENCE",
    path: "/news-analysis",
    color: "teal",
  },
  {
    title: "Risk Analysis",
    description:
      "Measure annualized volatility, maximum drawdown, sector risks, and cross-agent conflicts.",
    icon: "🛡️",
    category: "RISK",
    path: "/risk-analysis",
    color: "orange",
  },
  {
    title: "Research History",
    description:
      "Review previous stock research tasks and analysis activities.",
    icon: "🕘",
    category: "ACTIVITY",
    path: "/research-history",
    color: "purple",
  },
  {
    title: "My Watchlist",
    description:
      "Keep your selected stocks organized in one convenient place.",
    icon: "⭐",
    category: "SETTINGS",
    path: "/watchlist",
    color: "pink",
  },
];

const statusInfo = (status) => {
  const normalized = String(status || "").toLowerCase();

  if (["completed", "success"].includes(normalized)) {
    return { label: "Completed", className: "completed" };
  }

  if (["running", "in_progress", "in progress"].includes(normalized)) {
    return { label: "In Progress", className: "running" };
  }

  if (normalized === "partial") {
    return { label: "Partial", className: "partial" };
  }

  if (normalized === "failed") {
    return { label: "Failed", className: "failed" };
  }

  return { label: "Pending", className: "pending" };
};

const formatDate = (value) => {
  if (!value) return "Date unavailable";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return "Date unavailable";

  return date.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
};

function Dashboard() {
  const navigate = useNavigate();

  const [searchTerm, setSearchTerm] = useState("");
  const [tasks, setTasks] = useState([]);
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [taskError, setTaskError] = useState("");
  const [reportError, setReportError] = useState("");

  const handleLogout = () => {
    sessionStorage.removeItem("token");
    navigate("/login");
  };

  const fetchDashboardData = useCallback(async (manual = false) => {
    if (manual) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }

    setTaskError("");
    setReportError("");

    const [taskResult, reportResult] = await Promise.allSettled([
      api.get("/supervisor/tasks", {
        params: { limit: 10 },
      }),
      api.get("/reports"),
    ]);

    if (taskResult.status === "fulfilled") {
      const data = taskResult.value.data;
      setTasks(Array.isArray(data) ? data : []);
    } else {
      setTaskError(
        taskResult.reason?.response?.data?.detail ||
          "Unable to load research tasks."
      );
    }

    if (reportResult.status === "fulfilled") {
      const data = reportResult.value.data;
      setReports(Array.isArray(data) ? data : []);
    } else {
      setReportError(
        reportResult.reason?.response?.data?.detail ||
          "Unable to load recent reports."
      );
    }

    setLoading(false);
    setRefreshing(false);
  }, []);

  useEffect(() => {
    fetchDashboardData();

    const interval = window.setInterval(() => {
      fetchDashboardData(true);
    }, 30000);

    return () => window.clearInterval(interval);
  }, [fetchDashboardData]);

  const filteredItems = useMemo(() => {
    const searchText = searchTerm.toLowerCase().trim();

    if (!searchText) return dashboardItems;

    return dashboardItems.filter((item) =>
      `${item.title} ${item.description} ${item.category}`
        .toLowerCase()
        .includes(searchText)
    );
  }, [searchTerm]);

  const taskCounts = useMemo(() => {
    return tasks.reduce(
      (counts, task) => {
        const status = statusInfo(task.status).className;
        counts[status] = (counts[status] || 0) + 1;
        counts.total += 1;
        return counts;
      },
      {
        total: 0,
        completed: 0,
        running: 0,
        pending: 0,
        failed: 0,
        partial: 0,
      }
    );
  }, [tasks]);

  const recentReports = reports.slice(0, 5);
  const recentTasks = tasks.slice(0, 6);

  return (
    <div className="dashboard-layout">
      <aside className="dashboard-sidebar">
        <Link to="/dashboard" className="dashboard-brand">
          <div className="dashboard-brand-icon">M</div>
          <div>
            <strong>Market Research</strong>
            <span>AI WORKSPACE</span>
          </div>
        </Link>

        <div className="sidebar-label">WORKSPACE</div>

        <nav className="dashboard-navigation">
          <Link to="/dashboard" className="sidebar-link active">
            <span>⌂</span> Dashboard
          </Link>

          <Link to="/stock-research" className="sidebar-link">
            <span>📈</span> Stock Research
          </Link>

          <Link to="/supervisor-research" className="sidebar-link">
            <span>🤖</span> Full Market Research
          </Link>

          <Link to="/reports" className="sidebar-link">
            <span>📄</span> Research Reports
          </Link>

          <Link to="/technical-analysis" className="sidebar-link">
            <span>📊</span> Technical Analysis
          </Link>

          <Link to="/fundamental-analysis" className="sidebar-link">
            <span>🧮</span> Fundamental Analysis
          </Link>

          <Link to="/news-analysis" className="sidebar-link">
            <span>📰</span> News & Sentiment
          </Link>

          <Link to="/risk-analysis" className="sidebar-link">
            <span>🛡️</span> Risk Analysis
          </Link>

          <Link to="/research-history" className="sidebar-link">
            <span>🕘</span> Research History
          </Link>

          <Link to="/watchlist" className="sidebar-link">
            <span>⭐</span> Watchlist
          </Link>

          <Link to="/preferences" className="sidebar-link">
            <span>⚙️</span> Preferences
          </Link>
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-help">
            <span>💡</span>
            <div>
              <strong>Research smarter</strong>
              <p>Explore your AI research tools.</p>
            </div>
          </div>

          <button className="sidebar-logout" onClick={handleLogout}>
            <span>↪</span> Logout
          </button>
        </div>
      </aside>

      <main className="dashboard-main">
        <header className="dashboard-topbar">
          <div>
            <span className="topbar-label">YOUR WORKSPACE</span>
            <p>Dashboard / Overview</p>
          </div>

          <div className="topbar-user">
            <div className="user-avatar">M</div>
            <div>
              <strong>Research Workspace</strong>
              <span>Member</span>
            </div>
          </div>
        </header>

        <div className="dashboard-content">
          <section className="dashboard-welcome">
            <div>
              <span className="welcome-label">
                WELCOME TO YOUR WORKSPACE
              </span>

              <h1>
                Welcome to <span>Market Research AI</span>
              </h1>

              <p>
                Your intelligent workspace for stock research, technical
                analysis, AI-powered reports, and financial insights.
              </p>

              <button
                className="welcome-button"
                onClick={() => navigate("/supervisor-research")}
              >
                Start Full Market Research <span>→</span>
              </button>
            </div>

            <div className="welcome-decoration">
              <div className="decoration-circle">M</div>
              <div className="decoration-ring ring-one" />
              <div className="decoration-ring ring-two" />
            </div>
          </section>

          {/* Research statistics */}

          <section className="dashboard-stats">
            <div className="stat-card">
              <div className="stat-icon stat-blue">📋</div>
              <div>
                <span>Total Research Tasks</span>
                <strong>{loading ? "—" : taskCounts.total}</strong>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon stat-green">✓</div>
              <div>
                <span>Completed</span>
                <strong>{loading ? "—" : taskCounts.completed}</strong>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon stat-orange">◷</div>
              <div>
                <span>In Progress</span>
                <strong>{loading ? "—" : taskCounts.running}</strong>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon stat-purple">📄</div>
              <div>
                <span>Research Reports</span>
                <strong>{loading ? "—" : reports.length}</strong>
              </div>
            </div>
          </section>

          {/* Research task history */}

          <section className="dashboard-panel">
            <div className="panel-heading">
              <div>
                <span className="section-eyebrow">RESEARCH ACTIVITY</span>
                <h2>Recent Research Tasks</h2>
                <p>Track your latest AI research task execution.</p>
              </div>

              <div className="panel-actions">
                <button
                  className="refresh-button"
                  onClick={() => fetchDashboardData(true)}
                  disabled={refreshing}
                >
                  {refreshing ? "Refreshing..." : "↻ Refresh"}
                </button>

                <Link to="/research-history" className="panel-link">
                  View History →
                </Link>
              </div>
            </div>

            <div className="task-summary">
              <span>
                <i className="summary-dot completed-dot" />
                Completed: {taskCounts.completed}
              </span>
              <span>
                <i className="summary-dot running-dot" />
                In Progress: {taskCounts.running}
              </span>
              <span>
                <i className="summary-dot pending-dot" />
                Pending: {taskCounts.pending}
              </span>
              <span>
                <i className="summary-dot failed-dot" />
                Failed: {taskCounts.failed}
              </span>
            </div>

            {taskError && (
              <div className="dashboard-error">
                {taskError}
              </div>
            )}

            {loading ? (
              <div className="dashboard-loading">
                Loading research tasks...
              </div>
            ) : recentTasks.length === 0 ? (
              <div className="dashboard-empty-state">
                <span>📊</span>
                <h3>No research tasks yet</h3>
                <p>
                  Start your first full market research to see its progress
                  here.
                </p>
                <button
                  onClick={() => navigate("/supervisor-research")}
                >
                  Start Research
                </button>
              </div>
            ) : (
              <div className="task-table-wrapper">
                <table className="dashboard-task-table">
                  <thead>
                    <tr>
                      <th>Stock</th>
                      <th>Market</th>
                      <th>Period</th>
                      <th>Status</th>
                      <th>Created</th>
                    </tr>
                  </thead>

                  <tbody>
                    {recentTasks.map((task) => {
                      const status = statusInfo(task.status);

                      return (
                        <tr key={task.task_id}>
                          <td>
                            <strong className="task-ticker">
                              {task.ticker_symbol}
                            </strong>
                          </td>
                          <td>{task.market || "—"}</td>
                          <td>{task.requested_period || "—"}</td>
                          <td>
                            <span
                              className={`task-status ${status.className}`}
                            >
                              {status.label}
                            </span>
                          </td>
                          <td>{formatDate(task.created_at)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* Recent reports */}

          <section className="dashboard-panel">
            <div className="panel-heading">
              <div>
                <span className="section-eyebrow">GENERATED OUTPUT</span>
                <h2>Recent Research Reports</h2>
                <p>Quick access to your latest consolidated reports.</p>
              </div>

              <Link to="/reports" className="panel-link">
                All Reports →
              </Link>
            </div>

            {reportError && (
              <div className="dashboard-error">
                {reportError}
              </div>
            )}

            {loading ? (
              <div className="dashboard-loading">
                Loading reports...
              </div>
            ) : recentReports.length === 0 ? (
              <div className="dashboard-empty-state compact">
                <span>📄</span>
                <h3>No reports available</h3>
                <p>
                  Your generated research reports will appear here.
                </p>
              </div>
            ) : (
              <div className="recent-report-list">
                {recentReports.map((report) => {
                  const status = statusInfo(report.workflow_status);

                  return (
                    <Link
                      to={`/reports?report_id=${encodeURIComponent(
                        report.report_id
                      )}`}
                      className="recent-report-item"
                      key={report.report_id}
                    >
                      <div className="report-file-icon">📄</div>

                      <div className="report-item-details">
                        <strong>
                          {report.company_name || report.ticker || "Research Report"}
                        </strong>
                        <span>
                          {report.ticker || "—"} · {report.market || "Market"}
                        </span>
                        <small>{formatDate(report.created_at)}</small>
                      </div>

                      <span className={`task-status ${status.className}`}>
                        {status.label}
                      </span>

                      <span className="report-open-arrow">→</span>
                    </Link>
                  );
                })}
              </div>
            )}
          </section>

          {/* Workspace tools */}

          <section className="dashboard-section">
            <div className="section-heading">
              <div>
                <span className="section-eyebrow">YOUR TOOLS</span>
                <h2>Research Workspace</h2>
                <p>Choose a tool to continue your work.</p>
              </div>

              <div className="workspace-count">
                <strong>{dashboardItems.length}</strong>
                <span>TOOLS AVAILABLE</span>
              </div>
            </div>

            <div className="dashboard-search">
              <span className="search-icon">⌕</span>

              <input
                type="text"
                placeholder="Search research tools, analysis, watchlist..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />

              {searchTerm && (
                <button
                  className="clear-search"
                  onClick={() => setSearchTerm("")}
                  aria-label="Clear search"
                >
                  ×
                </button>
              )}
            </div>

            <div className="dashboard-cards">
              {filteredItems.map((item) => (
                <Link
                  to={item.path}
                  className="dashboard-card"
                  key={item.title}
                >
                  <div className="card-top">
                    <div className={`card-icon ${item.color}`}>
                      {item.icon}
                    </div>

                    <span className="card-arrow">↗</span>
                  </div>

                  <span className="card-category">{item.category}</span>
                  <h3>{item.title}</h3>
                  <p>{item.description}</p>

                  <div className="card-footer">
                    <span>Open workspace</span>
                    <span>→</span>
                  </div>
                </Link>
              ))}
            </div>

            {filteredItems.length === 0 && (
              <div className="dashboard-empty">
                <span>🔎</span>
                <h3>No tools found</h3>
                <p>Try searching with a different keyword.</p>

                <button onClick={() => setSearchTerm("")}>
                  Clear search
                </button>
              </div>
            )}
          </section>

          <section className="dashboard-info">
            <div className="info-icon">💡</div>
            <div>
              <strong>Make better-informed research decisions</strong>
              <p>
                Explore historical stock data, technical indicators,
                AI-generated research reports, and your saved stocks in one
                workspace.
              </p>
            </div>
          </section>

          <footer className="dashboard-footer">
            Market Research AI · Your intelligent research workspace
          </footer>
        </div>
      </main>
    </div>
  );
}

export default Dashboard;
