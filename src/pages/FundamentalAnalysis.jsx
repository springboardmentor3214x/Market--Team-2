import { useState, useEffect } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import api from "../services/api";
import "./FundamentalAnalysis.css";

const POPULAR_STOCKS = [
  { symbol: "INFY", name: "Infosys Limited" },
  { symbol: "TCS", name: "Tata Consultancy Services" },
  { symbol: "RELIANCE", name: "Reliance Industries" },
  { symbol: "AAPL", name: "Apple Inc." },
  { symbol: "IBM", name: "IBM" },
];

function formatNumber(val) {
  if (val === null || val === undefined) return "Unavailable";
  const abs = Math.abs(val);
  if (abs >= 1e12) return `${(val / 1e12).toFixed(2)} T`;
  if (abs >= 1e9) return `${(val / 1e9).toFixed(2)} B`;
  if (abs >= 1e6) return `${(val / 1e6).toFixed(2)} M`;
  return val.toLocaleString();
}

function FundamentalAnalysis() {
  const navigate = useNavigate();
  const location = useLocation();
  const searchParams = new URLSearchParams(location.search);
  const initialTicker = searchParams.get("ticker") || "";

  const [symbol, setSymbol] = useState(initialTicker);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const fetchFundamentals = async (tickerVal) => {
    const clean = tickerVal.trim().toUpperCase();
    if (!clean) {
      setError("Please enter a stock symbol.");
      return;
    }

    setLoading(true);
    setError("");
    try {
      const res = await api.get(`/analysis/fundamental/${encodeURIComponent(clean)}`);
      setData(res.data);
    } catch (err) {
      setError(
        err?.response?.data?.detail ||
          "Unable to load fundamental analysis right now. Ensure the backend is running."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (initialTicker) {
      fetchFundamentals(initialTicker);
    }
  }, [initialTicker]);

  const handleSubmit = (e) => {
    e.preventDefault();
    fetchFundamentals(symbol);
  };

  const getSignalClass = (sig) => {
    if (sig === "STRONG") return "sig-strong";
    if (sig === "MODERATE") return "sig-moderate";
    if (sig === "MIXED") return "sig-mixed";
    if (sig === "WEAK") return "sig-weak";
    return "sig-insufficient";
  };

  return (
    <div className="fund-page">
      <header className="fund-topbar">
        <button className="fund-back" onClick={() => navigate("/dashboard")}>
          ← Back to Dashboard
        </button>

        <div className="fund-brand">
          <div className="fund-brand-mark">M</div>
          <span>Market Research AI</span>
        </div>

        <span className="fund-workspace-label">Module 3 · Fundamental Analysis Agent</span>
      </header>

      <main className="fund-main">
        <section className="fund-card">
          <span className="fund-eyebrow">FUNDAMENTAL ANALYSIS</span>
          <h1>Company Financial Health & Ratios</h1>
          <p>
            Evaluate revenue, net income, profitability, debt stability, and valuation ratios
            (P/E, P/B, ROE) directly from stored or live financial statements.
          </p>

          <form className="fund-search-form" onSubmit={handleSubmit}>
            <input
              type="text"
              placeholder="Enter stock symbol (e.g. INFY, TCS, AAPL, IBM)"
              value={symbol}
              onChange={(e) => setSymbol(e.target.value)}
            />
            <button type="submit" disabled={loading}>
              {loading ? "Analyzing..." : "Run Fundamental Analysis"}
            </button>
          </form>

          <div className="fund-chips">
            <span>Popular:</span>
            {POPULAR_STOCKS.map((s) => (
              <button
                key={s.symbol}
                type="button"
                className="fund-chip"
                onClick={() => {
                  setSymbol(s.symbol);
                  fetchFundamentals(s.symbol);
                }}
              >
                {s.symbol} · {s.name}
              </button>
            ))}
          </div>

          {error && <div className="fund-error">{error}</div>}
        </section>

        {loading && (
          <section className="fund-loading">
            <div className="fund-spinner" />
            <p>Fetching financial statements and computing Python fundamental ratios...</p>
          </section>
        )}

        {!loading && data && (
          <>
            <section className="fund-card">
              <div className="fund-overview-top">
                <div>
                  <span className="fund-eyebrow">FINANCIAL OVERVIEW</span>
                  <h2>
                    {data.company_name || data.ticker} ({data.ticker})
                  </h2>
                </div>
                {data.signal && (
                  <span className={`fund-signal-badge ${getSignalClass(data.signal)}`}>
                    SIGNAL: {data.signal.replace("_", " ")}
                  </span>
                )}
              </div>

              <div className="fund-metrics-grid">
                <div className="fund-metric-box">
                  <span>Revenue</span>
                  <strong>{formatNumber(data.revenue)}</strong>
                </div>
                <div className="fund-metric-box">
                  <span>Net Income</span>
                  <strong>{formatNumber(data.net_income)}</strong>
                </div>
                <div className="fund-metric-box">
                  <span>Total Assets</span>
                  <strong>{formatNumber(data.total_assets)}</strong>
                </div>
                <div className="fund-metric-box">
                  <span>Total Debt</span>
                  <strong>{formatNumber(data.total_debt)}</strong>
                </div>
                <div className="fund-metric-box">
                  <span>Shareholders&apos; Equity</span>
                  <strong>{formatNumber(data.shareholders_equity)}</strong>
                </div>
                <div className="fund-metric-box">
                  <span>Net Margin</span>
                  <strong>{data.net_margin_pct !== null && data.net_margin_pct !== undefined ? `${data.net_margin_pct}%` : "Unavailable"}</strong>
                </div>
                <div className="fund-metric-box">
                  <span>Return on Equity (ROE)</span>
                  <strong>{data.roe !== null && data.roe !== undefined ? `${data.roe}%` : "Unavailable"}</strong>
                </div>
                <div className="fund-metric-box">
                  <span>P/E Ratio</span>
                  <strong>{data.pe_ratio !== null && data.pe_ratio !== undefined ? data.pe_ratio.toFixed(2) : "Unavailable"}</strong>
                </div>
                <div className="fund-metric-box">
                  <span>P/B Ratio</span>
                  <strong>{data.pb_ratio !== null && data.pb_ratio !== undefined ? data.pb_ratio.toFixed(2) : "Unavailable"}</strong>
                </div>
                <div className="fund-metric-box">
                  <span>Debt / Assets</span>
                  <strong>{data.debt_to_assets !== null && data.debt_to_assets !== undefined ? `${(data.debt_to_assets * 100).toFixed(1)}%` : "Unavailable"}</strong>
                </div>
                <div className="fund-metric-box">
                  <span>Debt / Equity</span>
                  <strong>{data.debt_to_equity !== null && data.debt_to_equity !== undefined ? data.debt_to_equity.toFixed(2) : "Unavailable"}</strong>
                </div>
                <div className="fund-metric-box">
                  <span>Asset Turnover</span>
                  <strong>{data.asset_turnover !== null && data.asset_turnover !== undefined ? data.asset_turnover.toFixed(2) : "Unavailable"}</strong>
                </div>
              </div>
            </section>

            <section className="fund-grid-two">
              <div className="fund-card">
                <span className="fund-eyebrow">PROFITABILITY</span>
                <h3>Profitability Assessment</h3>
                <p>{data.profitability_summary || "Profitability summary unavailable due to missing income statement inputs."}</p>
              </div>

              <div className="fund-card">
                <span className="fund-eyebrow">STABILITY & DEBT</span>
                <h3>Financial Stability</h3>
                <p>{data.financial_stability || "Debt stability summary unavailable due to missing balance sheet inputs."}</p>
              </div>

              <div className="fund-card">
                <span className="fund-eyebrow">HISTORICAL CONTEXT</span>
                <h3>Historical Comparison</h3>
                <p>{data.historical_comparison || "Unavailable"}</p>
              </div>

              <div className="fund-card">
                <span className="fund-eyebrow">PEER BENCHMARKING</span>
                <h3>Peer Comparison</h3>
                <p>{data.peer_comparison || "Unavailable"}</p>
              </div>
            </section>

            {(data.warnings?.length > 0 || data.data_limitations?.length > 0) && (
              <section className="fund-card fund-notes-card">
                <span className="fund-eyebrow">TRANSPARENCY & DATA GAPS</span>
                <h3>Warnings & Data Limitations</h3>
                {data.warnings?.map((w, idx) => (
                  <p key={`w-${idx}`} className="fund-warn-line">⚠ {w}</p>
                ))}
                {data.data_limitations?.map((l, idx) => (
                  <p key={`l-${idx}`} className="fund-limit-line">ℹ {l}</p>
                ))}
              </section>
            )}
          </>
        )}

        {!loading && !data && (
          <section className="fund-empty">
            <div className="fund-empty-icon">🏦</div>
            <h2>Inspect Company Fundamentals</h2>
            <p>
              Search a stock symbol above to calculate profitability margins, ROE, leverage ratios,
              and valuation multiples with explicit data-limitation reporting.
            </p>
          </section>
        )}
      </main>
    </div>
  );
}

export default FundamentalAnalysis;
