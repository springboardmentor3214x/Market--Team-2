import { useState, useEffect } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import api from "../services/api";
import "./RiskAnalysis.css";

const POPULAR_STOCKS = [
  { symbol: "INFY", name: "Infosys Limited" },
  { symbol: "TCS", name: "Tata Consultancy Services" },
  { symbol: "RELIANCE", name: "Reliance Industries" },
  { symbol: "AAPL", name: "Apple Inc." },
  { symbol: "IBM", name: "IBM" },
];

function RiskAnalysis() {
  const navigate = useNavigate();
  const location = useLocation();
  const searchParams = new URLSearchParams(location.search);
  const initialTicker = searchParams.get("ticker") || "";

  const [symbol, setSymbol] = useState(initialTicker);
  const [period, setPeriod] = useState("1y");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const fetchRiskAnalysis = async (tickerVal, selectedPeriod = period) => {
    const clean = tickerVal.trim().toUpperCase();
    if (!clean) {
      setError("Please enter a stock symbol.");
      return;
    }

    setLoading(true);
    setError("");
    try {
      const res = await api.get(`/analysis/risk/${encodeURIComponent(clean)}`, {
        params: { period: selectedPeriod },
      });
      setData(res.data);
    } catch (err) {
      setError(
        err?.response?.data?.detail ||
          "Unable to perform risk analysis right now. Ensure the backend is running."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (initialTicker) {
      fetchRiskAnalysis(initialTicker, period);
    }
  }, [initialTicker]);

  const handleSubmit = (e) => {
    e.preventDefault();
    fetchRiskAnalysis(symbol, period);
  };

  const getRiskBadgeClass = (level) => {
    if (level === "low") return "risk-low";
    if (level === "moderate") return "risk-moderate";
    if (level === "high") return "risk-high";
    if (level === "very_high") return "risk-very-high";
    return "risk-undetermined";
  };

  return (
    <div className="risk-page">
      <header className="risk-topbar">
        <button className="risk-back" onClick={() => navigate("/dashboard")}>
          ← Back to Dashboard
        </button>

        <div className="risk-brand">
          <div className="risk-brand-mark">M</div>
          <span>Market Research AI</span>
        </div>

        <span className="risk-workspace-label">Module 3 · Risk Analysis Agent</span>
      </header>

      <main className="risk-main">
        <section className="risk-card">
          <span className="risk-eyebrow">RISK & RELIABILITY ASSESSMENT</span>
          <h1>Volatility, Drawdown & Cross-Agent Conflicts</h1>
          <p>
            Calculates annualized historical volatility and maximum drawdown from historical prices,
            identifies financial and sector risks, and checks for conflicting signals across
            Fundamental, Technical, and News agents.
          </p>

          <form className="risk-search-form" onSubmit={handleSubmit}>
            <input
              type="text"
              placeholder="Enter stock symbol (e.g. INFY, TCS, AAPL, IBM)"
              value={symbol}
              onChange={(e) => setSymbol(e.target.value)}
            />
            <select value={period} onChange={(e) => setPeriod(e.target.value)}>
              <option value="3mo">3 Months</option>
              <option value="6mo">6 Months</option>
              <option value="1y">1 Year</option>
            </select>
            <button type="submit" disabled={loading}>
              {loading ? "Assessing..." : "Assess Risk"}
            </button>
          </form>

          <div className="risk-chips">
            <span>Popular:</span>
            {POPULAR_STOCKS.map((s) => (
              <button
                key={s.symbol}
                type="button"
                className="risk-chip"
                onClick={() => {
                  setSymbol(s.symbol);
                  fetchRiskAnalysis(s.symbol, period);
                }}
              >
                {s.symbol} · {s.name}
              </button>
            ))}
          </div>

          {error && <div className="risk-error">{error}</div>}
        </section>

        {loading && (
          <section className="risk-loading">
            <div className="risk-spinner" />
            <p>Computing volatility, maximum drawdown, and cross-checking agent outputs...</p>
          </section>
        )}

        {!loading && data && (
          <>
            <section className="risk-card">
              <div className="risk-overview-top">
                <div>
                  <span className="risk-eyebrow">OVERALL RISK PROFILE</span>
                  <h2>
                    {data.company_name || data.ticker} ({data.ticker})
                  </h2>
                </div>
                <span className={`risk-badge ${getRiskBadgeClass(data.risk_level)}`}>
                  RISK LEVEL: {data.risk_level.replace("_", " ").toUpperCase()}
                </span>
              </div>

              <div className="risk-metrics-grid">
                <div className="risk-metric-box">
                  <span>Historical Volatility (Annualized)</span>
                  <strong>
                    {data.historical_volatility !== null && data.historical_volatility !== undefined
                      ? `${data.historical_volatility}%`
                      : "Unavailable"}
                  </strong>
                </div>
                <div className="risk-metric-box">
                  <span>Maximum Drawdown</span>
                  <strong>
                    {data.maximum_drawdown !== null && data.maximum_drawdown !== undefined
                      ? `${(data.maximum_drawdown * 100).toFixed(2)}%`
                      : "Unavailable"}
                  </strong>
                </div>
                <div className="risk-metric-box">
                  <span>Evaluation Period</span>
                  <strong>{data.volatility_period || period}</strong>
                </div>
                <div className="risk-metric-box">
                  <span>Cross-Agent Conflicts</span>
                  <strong>{data.agent_conflicts?.length || 0}</strong>
                </div>
              </div>

              {data.explanation && <p className="risk-explanation">{data.explanation}</p>}
            </section>

            {data.agent_conflicts?.length > 0 && (
              <section className="risk-card risk-conflict-card">
                <span className="risk-eyebrow">CROSS-AGENT DISAGREEMENTS</span>
                <h3>Conflicting Findings Identified</h3>
                <ul>
                  {data.agent_conflicts.map((c, idx) => (
                    <li key={idx}>{c}</li>
                  ))}
                </ul>
              </section>
            )}

            <section className="risk-grid-two">
              <div className="risk-card">
                <span className="risk-eyebrow">FINANCIAL & SECTOR RISKS</span>
                <h3>Major Risk Factors</h3>
                {data.major_risks?.length > 0 ? (
                  <ul>
                    {data.major_risks.map((r, idx) => (
                      <li key={idx}>{r}</li>
                    ))}
                  </ul>
                ) : (
                  <p>No specific financial or sector risks flagged from available metrics.</p>
                )}
              </div>

              <div className="risk-card">
                <span className="risk-eyebrow">SCENARIO PLANNING</span>
                <h3>Alternative Scenarios</h3>
                <ul>
                  {(data.alternative_scenarios || []).map((s, idx) => (
                    <li key={idx}>{s}</li>
                  ))}
                </ul>
              </div>
            </section>

            {(data.warnings?.length > 0 || data.data_limitations?.length > 0) && (
              <section className="risk-card risk-notes-card">
                <span className="risk-eyebrow">UNCERTAINTY & LIMITATIONS</span>
                <h3>Missing Data & Reliability Notes</h3>
                {data.warnings?.map((w, idx) => (
                  <p key={`w-${idx}`} className="risk-warn-line">⚠ {w}</p>
                ))}
                {data.data_limitations?.map((l, idx) => (
                  <p key={`l-${idx}`} className="risk-limit-line">ℹ {l}</p>
                ))}
              </section>
            )}
          </>
        )}

        {!loading && !data && (
          <section className="risk-empty">
            <div className="risk-empty-icon">🛡️</div>
            <h2>Evaluate Stock Risk & Reliability</h2>
            <p>
              Select a stock symbol above to compute annualized volatility, maximum drawdown, and
              cross-agent conflict checks across Fundamental, Technical, and News agents.
            </p>
          </section>
        )}
      </main>
    </div>
  );
}

export default RiskAnalysis;
