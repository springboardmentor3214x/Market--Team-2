
import { useState } from "react";
import { Link } from "react-router-dom";
import api from "../services/api";
import "./SupervisorResearch.css";

function SupervisorResearch() {
  const [ticker, setTicker] = useState("TCS");
  const [market, setMarket] = useState("NSE");
  const [period, setPeriod] = useState("1y");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleResearch = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setResult(null);

    try {
      const response = await api.post("/supervisor/research", {
        ticker_symbol: ticker.trim().toUpperCase(),
        market,
        requested_period: period,
      });
      setResult(response.data);
    } catch (err) {
      setError(
        err.response?.data?.detail ||
        "Unable to complete research. Check backend connection and login."
      );
    } finally {
      setLoading(false);
    }
  };

  const report = result?.report || {};
  const agents = report.agents || {};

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
        !["warnings", "data_limitations", "articles", "key_events",
          "corporate_events", "alternative_scenarios", "major_risks",
          "financial_risks", "sector_risks", "agent_conflicts",
          "conflicting_reports", "conflict_details"].includes(key) &&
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

      <section className="supervisor-form-section">
        <h2>Start Multi-Agent Research</h2>
        <p>The Supervisor coordinates Fundamental, Technical, News, and Risk Analysis agents.</p>

        <form onSubmit={handleResearch}>
          <label>
            Stock Ticker
            <input
              value={ticker}
              onChange={(e) => setTicker(e.target.value)}
              placeholder="Enter ticker, e.g. TCS"
              maxLength={20}
              required
            />
          </label>

          <label>
            Market
            <select value={market} onChange={(e) => setMarket(e.target.value)}>
              <option value="NSE">NSE</option>
              <option value="BSE">BSE</option>
              <option value="US">US</option>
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

          <button type="submit" disabled={loading || !ticker.trim()}>
            {loading ? "Research in progress..." : "Run Full Market Research"}
          </button>
        </form>

        {loading && (
          <p className="supervisor-loading">
            The Supervisor is coordinating all four agents. Please wait.
          </p>
        )}
        {error && <div className="supervisor-error">{error}</div>}
      </section>

      {result && (
        <section className="supervisor-results">
          <div className="supervisor-result-heading">
            <div>
              <span className="supervisor-eyebrow">CONSOLIDATED RESULTS</span>
              <h2>{result.ticker_symbol} Research Report</h2>
            </div>
            <span className={`supervisor-status ${result.final_status === "COMPLETED" ? "success" : "warning"}`}>
              {result.final_status || "STATUS UNKNOWN"}
            </span>
          </div>

          <div className="supervisor-summary">
            <h3>Supervisor Summary</h3>
            <p>{result.summary || "No summary returned."}</p>
          </div>

          <h3>Agent Execution Status</h3>
          <div className="supervisor-agent-grid">
            {Object.entries(result.agent_status || {}).map(([name, status]) => (
              <div className="supervisor-agent-card" key={name}>
                <span>{formatLabel(name)}</span>
                <strong>{displayValue(status)}</strong>
              </div>
            ))}
          </div>

          <div className="supervisor-report">
            <h3>Company Overview</h3>
            <div className="supervisor-metric-grid">
              {renderCards(report.metadata)}
            </div>
          </div>

          <div className="supervisor-report">
            <h3>Data Validation</h3>
            <div className="supervisor-metric-grid">
              {renderCards(report.validation_report)}
            </div>
          </div>

          {Object.entries(agents).map(([name, data]) => (
            <div className="supervisor-report" key={name}>
              <h3>{formatLabel(name)} Analysis</h3>
              <div className="supervisor-metric-grid">
                {renderCards(data)}
              </div>

              {data.summary && <p>{data.summary}</p>}
              {data.explanation && <p>{data.explanation}</p>}
              {data.profitability_summary && <p>{data.profitability_summary}</p>}
              {data.financial_stability && <p>{data.financial_stability}</p>}

              {renderList("Key Events", data.key_events)}
              {renderList("Major Risks", data.major_risks)}
              {renderList("Financial Risks", data.financial_risks)}
              {renderList("Warnings", data.warnings)}
              {renderList("Data Limitations", data.data_limitations)}
            </div>
          ))}

          {["warnings", "errors", "missing_data", "conflicts"].map((key) => (
            <div className="supervisor-report" key={key}>
              <h3>{formatLabel(key)}</h3>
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
            <summary>View Full JSON (Developer Details)</summary>
            <pre>{JSON.stringify(report, null, 2)}</pre>
          </details>
        </section>
      )}
    </div>
  );
}

export default SupervisorResearch;
