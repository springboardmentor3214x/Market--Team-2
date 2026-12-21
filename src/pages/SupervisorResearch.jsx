import { useState } from "react";
import { Link } from "react-router-dom";
import api from "../services/api";
import "./SupervisorResearch.css";

const ALL_AGENTS = [
  { id: "fundamental", label: "Fundamental" },
  { id: "technical", label: "Technical" },
  { id: "news", label: "News & Sentiment" },
  { id: "risk", label: "Risk" },
];

const AGENT_ORDER = ["fundamental", "technical", "news", "risk"];

function SupervisorResearch() {
  const [ticker, setTicker] = useState("TCS");
  const [market, setMarket] = useState("NSE");
  const [period, setPeriod] = useState("6mo");
  const [selectedAgents, setSelectedAgents] = useState(AGENT_ORDER);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [downloadingFormat, setDownloadingFormat] = useState("");
  const [error, setError] = useState("");

  const toggleAgent = (agentId) => {
    setSelectedAgents((prev) =>
      prev.includes(agentId)
        ? prev.filter((item) => item !== agentId)
        : AGENT_ORDER.filter((item) => item === agentId || prev.includes(item))
    );
  };

  const handleResearch = async (e) => {
    e.preventDefault();
    if (!selectedAgents.length) {
      setError("Please select at least one analysis agent.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const response = await api.post("/supervisor/research", {
        ticker: ticker.trim().toUpperCase(),
        market,
        period,
        agents: selectedAgents,
      });
      setResult(response.data);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(
        typeof detail === "string"
          ? detail
          : "Unable to complete research. Check backend connection and login."
      );
    } finally {
      setLoading(false);
    }
  };

  const displayValue = (value) => {
    if (value === null || value === undefined || value === "") return "Not available";
    if (typeof value === "boolean") return value ? "Yes" : "No";
    if (Array.isArray(value)) return value.length ? value.join(", ") : "None";
    if (typeof value === "object") return JSON.stringify(value);
    return String(value);
  };

  const formatLabel = (key) =>
    key.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());

  const formatNumber = (value) => {
    if (typeof value !== "number") return displayValue(value);
    return value.toLocaleString("en-IN", { maximumFractionDigits: 2 });
  };

  const renderCards = (data, excluded = []) =>
    Object.entries(data || {})
      .filter(([key, value]) =>
        !excluded.includes(key) &&
        ![
          "warnings",
          "data_limitations",
          "articles",
          "key_events",
          "corporate_events",
          "alternative_scenarios",
          "major_risks",
          "financial_risks",
          "sector_risks",
          "agent_conflicts",
          "conflicting_reports",
          "conflict_details",
          "price_series",
          "historical_comparison",
          "peer_comparison",
          "summary",
          "explanation",
          "profitability_summary",
          "financial_stability",
        ].includes(key) &&
        (typeof value !== "object" || value === null)
      )
      .map(([key, value]) => (
        <div className="supervisor-metric" key={key}>
          <span>{formatLabel(key)}</span>
          <strong>{typeof value === "number" ? formatNumber(value) : displayValue(value)}</strong>
        </div>
      ));

  const renderList = (title, items) => {
    if (!Array.isArray(items) || !items.length) return null;
    return (
      <div className="supervisor-detail-list">
        <h4>{title}</h4>
        <ul>
          {items.map((item, index) => (
            <li key={index}>
              {typeof item === "object" ? displayValue(item) : item}
            </li>
          ))}
        </ul>
      </div>
    );
  };

  const statusClass = (wfStatus) => {
    if (wfStatus === "completed") return "success";
    if (wfStatus === "partial") return "warning";
    return "error";
  };

  const handleDownloadReport = async (format) => {
    if (!result?.task_id) return;
    setDownloadingFormat(format);
    setError("");
    try {
      const response = await api.get(`/reports/${result.task_id}/download`, {
        params: { format },
        responseType: "blob",
      });
      const ext = format === "pdf" ? "pdf" : "md";
      const dispo = response.headers?.["content-disposition"] || "";
      const match = dispo.match(/filename="?([^";]+)"?/i);
      const filename = match?.[1] || `${result.ticker || "STOCK"}_research_report.${ext}`;
      const blobUrl = window.URL.createObjectURL(response.data);
      const anchor = document.createElement("a");
      anchor.href = blobUrl;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.URL.revokeObjectURL(blobUrl);
    } catch {
      setError(`Unable to download ${format.toUpperCase()} report. Check that the task persisted cleanly.`);
    } finally {
      setDownloadingFormat("");
    }
  };

  const agentSections = AGENT_ORDER
    .map((name) => [name, result?.[name]])
    .filter(([, data]) => data && typeof data === "object");

  const completedAgentsCount = Object.values(result?.agent_statuses || {}).filter(
    (entry) => entry?.status === "completed"
  ).length;

  return (
    <div className="supervisor-page">
      <header className="supervisor-header">
        <div>
          <span className="supervisor-eyebrow">MODULE 7 · AI ORCHESTRATION</span>
          <h1>Full Market Research</h1>
          <p>One research request. Four specialized agents. One consolidated report.</p>
        </div>
        <Link to="/dashboard" className="supervisor-back">
          ← Dashboard
        </Link>
      </header>

      <section className="supervisor-form-card">
        <h2>Start Multi-Agent Research</h2>
        <p>
          The LangGraph Supervisor coordinates Fundamental, Technical, News, and Risk Analysis
          agents with shared market data and semantic validation.
        </p>

        <form onSubmit={handleResearch}>
          <label>
            Stock Ticker
            <input
              value={ticker}
              onChange={(e) => setTicker(e.target.value)}
              placeholder="Enter ticker, e.g. INFY, TCS, AAPL"
              maxLength={20}
              required
            />
          </label>

          <label>
            Market
            <select value={market} onChange={(e) => setMarket(e.target.value)}>
              <option value="AUTO">Auto Detect</option>
              <option value="NSE">NSE (India)</option>
              <option value="BSE">BSE (India)</option>
              <option value="NASDAQ">NASDAQ (US)</option>
              <option value="NYSE">NYSE (US)</option>
            </select>
          </label>

          <label>
            Research Period
            <select value={period} onChange={(e) => setPeriod(e.target.value)}>
              <option value="1mo">1 Month</option>
              <option value="3mo">3 Months</option>
              <option value="6mo">6 Months</option>
              <option value="1y">1 Year</option>
              <option value="2y">2 Years</option>
            </select>
          </label>

          <div className="supervisor-agents-selector">
            <span className="supervisor-agents-label">Agents to Execute</span>
            <div className="supervisor-agent-chips">
              {ALL_AGENTS.map((agent) => {
                const checked = selectedAgents.includes(agent.id);
                return (
                  <label
                    key={agent.id}
                    className={`supervisor-agent-chip ${checked ? "selected" : ""}`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleAgent(agent.id)}
                    />
                    {agent.label}
                  </label>
                );
              })}
            </div>
          </div>

          <button
            type="submit"
            disabled={loading || !ticker.trim() || selectedAgents.length === 0}
          >
            {loading ? "Research in progress..." : "Run Full Market Research"}
          </button>
        </form>

        {loading && (
          <p className="supervisor-loading">
            The LangGraph Supervisor is coordinating the selected agents. Please wait.
          </p>
        )}
        {error && <div className="supervisor-error">{error}</div>}
      </section>

      {result && (
        <section className="supervisor-results">
          <div className="supervisor-result-heading">
            <div>
              <span className="supervisor-eyebrow">CONSOLIDATED RESULTS</span>
              <h2>
                {result.company_name
                  ? `${result.company_name} (${result.ticker})`
                  : `${result.ticker} Research Report`}
              </h2>
            </div>
            <div className="supervisor-badges">
              <span className={`supervisor-status ${statusClass(result.workflow_status)}`}>
                {result.workflow_status || "unknown"}
              </span>
              <span className="supervisor-status neutral">
                {formatLabel(result.report_completeness || "unavailable")}
              </span>
            </div>
          </div>

          <div className="supervisor-summary">
            <h3>Supervisor Summary</h3>
            <p>
              Executed {result.requested_agents?.length || 0} requested agent(s) for{" "}
              <strong>{result.ticker}</strong> ({result.market}, {result.period}):{" "}
              <strong>{completedAgentsCount}</strong> completed. Ready for Module 8 report:{" "}
              <strong>{result.ready_for_report ? "Yes" : "No"}</strong>.
            </p>
            {result.task_id && (
              <div className="supervisor-report-actions">
                <Link
                  to={`/reports?task_id=${result.task_id}`}
                  className="supervisor-action-btn primary"
                >
                  Open Full Report
                </Link>
                <button
                  type="button"
                  className="supervisor-action-btn"
                  onClick={() => handleDownloadReport("pdf")}
                  disabled={!!downloadingFormat}
                >
                  {downloadingFormat === "pdf" ? "Preparing PDF..." : "Download PDF"}
                </button>
                <button
                  type="button"
                  className="supervisor-action-btn"
                  onClick={() => handleDownloadReport("markdown")}
                  disabled={!!downloadingFormat}
                >
                  {downloadingFormat === "markdown" ? "Preparing MD..." : "Download Markdown"}
                </button>
              </div>
            )}
            <div className="supervisor-metric-grid">
              <div className="supervisor-metric">
                <span>Task ID</span>
                <strong>{displayValue(result.task_id)}</strong>
              </div>
              <div className="supervisor-metric">
                <span>Data Sources</span>
                <strong>{displayValue(result.data_sources)}</strong>
              </div>
              <div className="supervisor-metric">
                <span>Retrieved At</span>
                <strong>{displayValue(result.retrieved_at)}</strong>
              </div>
            </div>
          </div>

          <h3 className="supervisor-section-title">Agent Execution Status</h3>
          <div className="supervisor-agent-grid">
            {AGENT_ORDER.map((name) => {
              const info = result.agent_statuses?.[name];
              if (!info) return null;
              return (
                <div className="supervisor-agent-card" key={name}>
                  <span>{formatLabel(name)}</span>
                  <strong>{info.status}</strong>
                  <div className="supervisor-agent-meta">
                    Attempts: {info.attempts ?? 0} · Validation: {info.validation_status || "n/a"}
                  </div>
                </div>
              );
            })}
          </div>

          {agentSections.map(([name, data]) => (
            <div className="supervisor-report" key={name}>
              <h3>{formatLabel(name)} Analysis</h3>
              <div className="supervisor-metric-grid">{renderCards(data)}</div>

              {data.summary && <p>{data.summary}</p>}
              {data.explanation && <p>{data.explanation}</p>}
              {data.profitability_summary && <p>{data.profitability_summary}</p>}
              {data.financial_stability && <p>{data.financial_stability}</p>}

              {Array.isArray(data.articles) && data.articles.length > 0 && (
                <div className="supervisor-detail-list">
                  <h4>News Articles</h4>
                  <ul>
                    {data.articles.map((article, idx) => (
                      <li key={idx}>
                        <a
                          href={article.url}
                          target="_blank"
                          rel="noreferrer"
                          className="supervisor-article-link"
                        >
                          {article.headline}
                        </a>{" "}
                        — {article.source} ({article.published_at}) [{article.sentiment || "neutral"}]
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {renderList("Corporate / Key Events", data.corporate_events || data.key_events)}
              {renderList("Major Risks", data.major_risks)}
              {renderList("Financial Risks", data.financial_risks)}
              {renderList("Sector Risks", data.sector_risks)}
              {renderList("Alternative Scenarios", data.alternative_scenarios)}
              {renderList("Warnings", data.warnings)}
              {renderList("Data Limitations", data.data_limitations)}
            </div>
          ))}

          {[
            ["conflicting_findings", "Conflicting Findings"],
            ["warnings", "Warnings"],
            ["data_limitations", "Data Limitations"],
            ["execution_trace", "LangGraph Execution Trace"],
          ].map(([key, title]) => (
            <div className="supervisor-report" key={key}>
              <h3>{title}</h3>
              {result[key]?.length ? (
                <ul>
                  {result[key].map((item, index) => (
                    <li key={index}>{displayValue(item)}</li>
                  ))}
                </ul>
              ) : (
                <p>None reported.</p>
              )}
            </div>
          ))}

          <details className="supervisor-report">
            <summary>View Full Response &amp; Module 8 Handoff JSON</summary>
            <pre>{JSON.stringify(result, null, 2)}</pre>
          </details>
        </section>
      )}
    </div>
  );
}

export default SupervisorResearch;
