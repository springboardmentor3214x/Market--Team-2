
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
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
      "View complete Sections A–G equity research reports with charts, conflicts, citations, and PDF/Markdown export.",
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
    icon: "🏦",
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
      "Review your previous stock research and analysis activities.",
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
    category: "TRACKING",
    path: "/watchlist",
    color: "orange",
  },
  {
    title: "Preferences",
    description:
      "Manage your research preferences and customize your workspace.",
    icon: "⚙️",
    category: "SETTINGS",
    path: "/preferences",
    color: "pink",
  },
];

function Dashboard() {
  const navigate = useNavigate();
  const [searchTerm, setSearchTerm] = useState("");

  const handleLogout = () => {
    sessionStorage.removeItem("token");
    navigate("/login");
  };

  const filteredItems = dashboardItems.filter((item) => {
    const searchText = searchTerm.toLowerCase();

    return (
      item.title.toLowerCase().includes(searchText) ||
      item.description.toLowerCase().includes(searchText) ||
      item.category.toLowerCase().includes(searchText)
    );
  });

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
            <span>🏦</span> Fundamental Analysis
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
            <span>⭐</span> My Watchlist
          </Link>

          <div className="sidebar-label sidebar-settings-label">
            PERSONAL
          </div>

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
              <span className="welcome-label">WELCOME TO YOUR WORKSPACE</span>

              <h1>
                Welcome to <span>Market Research AI</span>
              </h1>

              <p>
                Your intelligent workspace for stock research,
                technical analysis, and financial insights.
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
                and your saved research in one workspace.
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
