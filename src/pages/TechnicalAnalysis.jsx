
import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceLine
} from "recharts";

import "./TechnicalAnalysis.css";

function TechnicalAnalysis() {
  const location = useLocation();
  const navigate = useNavigate();

  const stockFromModule2 = location.state?.stock;
  const historicalDataFromModule2 = location.state?.historicalData;
  const dataSourceFromModule2 = location.state?.dataSource;

  const [symbol, setSymbol] = useState(
    stockFromModule2?.symbol || "IBM"
  );

  const [analysis, setAnalysis] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleAnalyze = async (event) => {
    event.preventDefault();

    const stockSymbol = symbol.trim().toUpperCase();

    if (!stockSymbol) {
      setError("Please enter a stock symbol.");
      return;
    }

    const token = sessionStorage.getItem("token");

    if (!token) {
      setError("Your session has expired. Please log in again.");
      return;
    }

    setLoading(true);
    setError("");
    setAnalysis(null);

    try {
      const requestBody = {
        symbol: stockSymbol,
        outputsize: "compact"
      };

      if (
        historicalDataFromModule2 &&
        historicalDataFromModule2.length > 0 &&
        stockFromModule2?.symbol === stockSymbol
      ) {
        requestBody.historical_data = historicalDataFromModule2;
        requestBody.data_source =
          dataSourceFromModule2 || "Module 2 Stock Research";
      }

      const response = await fetch(
        "http://127.0.0.1:8000/technical-analysis/analyze",
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`
          },
          body: JSON.stringify(requestBody)
        }
      );

      const result = await response.json();

      if (!response.ok) {
        throw new Error(
          result.detail || "Unable to perform technical analysis."
        );
      }

      setAnalysis(result);
    } catch (err) {
      setError(err.message || "Something went wrong.");
    } finally {
      setLoading(false);
    }
  };

  const chartData = analysis?.historical_data || [];
  const summary = analysis?.summary;

  const formatNumber = (value) => {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) {
      return "N/A";
    }

    return Number(value).toFixed(2);
  };

  const getConditionClass = (condition) => {
    const value = String(condition || "").toLowerCase();

    if (value.includes("bullish")) return "condition-bullish";
    if (value.includes("bearish")) return "condition-bearish";

    return "condition-neutral";
  };

  return (
    <div className="technical-page">
      <header className="technical-topbar">
        <button
          className="technical-back"
          type="button"
          onClick={() => navigate("/stock-research")}
        >
          ← Stock Research
        </button>

        <div className="technical-brand">
          <span className="technical-brand-mark">M</span>
          <span>Market Research AI</span>
        </div>

        <span className="technical-workspace-label">
          Analytics Workspace
        </span>
      </header>

      <main className="technical-main">
        <section className="technical-hero">
          <div>
            <p className="technical-eyebrow">MODULE 4 · MARKET INTELLIGENCE</p>
            <h1>Technical Analysis</h1>
            <p>
              Understand historical market behaviour through technical
              indicators, price trends and volatility analysis.
            </p>
          </div>

          <div className="technical-hero-icon">⌁</div>
        </section>

        {stockFromModule2 && (
          <section className="technical-source-panel">
            <div className="source-panel-icon">↗</div>

            <div className="source-panel-content">
              <span className="source-panel-label">
                MODULE 2 DATA INTEGRATION
              </span>
              <h3>{stockFromModule2.name}</h3>
              <p>
                Symbol: <strong>{stockFromModule2.symbol}</strong>
                <span className="source-dot">•</span>
                Source: <strong>
                  {dataSourceFromModule2 || "Module 2 Stock Research"}
                </strong>
                <span className="source-dot">•</span>
                Records received: <strong>
                  {historicalDataFromModule2?.length || 0}
                </strong>
              </p>
            </div>

            <span className="source-connected">Data transferred</span>
          </section>
        )}

        <section className="technical-search-panel">
          <div>
            <p className="technical-eyebrow">ANALYSIS INPUT</p>
            <h2>Analyze a Stock</h2>
            <p>Enter a valid stock symbol to calculate technical indicators.</p>
          </div>

          <form className="technical-search" onSubmit={handleAnalyze}>
            <div className="technical-input-wrap">
              <span>⌕</span>
              <input
                type="text"
                value={symbol}
                onChange={(event) => setSymbol(event.target.value)}
                placeholder="Enter stock symbol (e.g. IBM)"
                maxLength={20}
                aria-label="Stock symbol"
              />
            </div>

            <button type="submit" disabled={loading}>
              {loading ? "Analyzing..." : "Analyze Stock"}
              {!loading && <span> →</span>}
            </button>
          </form>

          <div className="technical-hint">
            Example symbols: IBM, INFY, AAPL, TCS
          </div>

          {error && (
            <div className="technical-error">
              <span>!</span>
              {error}
            </div>
          )}
        </section>

        {loading && (
          <section className="technical-loading-panel">
            <div className="technical-spinner" />
            <h3>Analyzing market data...</h3>
            <p>
              Fetching historical prices and calculating technical indicators.
              Please wait.
            </p>
          </section>
        )}

        {analysis && summary && (
          <>
            <section className="technical-result-heading">
              <div>
                <p className="technical-eyebrow">ANALYSIS RESULTS</p>
                <h2>{analysis.symbol} Market Overview</h2>
                <p>Technical analysis generated from historical market data.</p>
              </div>

              <span className="technical-record-badge">
                {analysis.record_count} records analyzed
              </span>
            </section>

            <section className="technical-stock-overview">
              <div className="overview-item">
                <span>Stock Symbol</span>
                <strong className="overview-symbol">{analysis.symbol}</strong>
                <small>Selected company</small>
              </div>

              <div className="overview-item">
                <span>Latest Closing Price</span>
                <strong>{formatNumber(summary.latest_close)}</strong>
                <small>Latest available close</small>
              </div>

              <div className="overview-item">
                <span>Data Source</span>
                <strong className="overview-source">
                  {analysis.data_source || "Not specified"}
                </strong>
                <small>Historical data provider</small>
              </div>
            </section>

            <section className="technical-results-section">
              <div className="technical-section-heading">
                <div>
                  <p className="technical-eyebrow">MARKET SNAPSHOT</p>
                  <h2>Market Condition Summary</h2>
                </div>
              </div>

              <div className="technical-summary-grid">
                <div className="technical-metric-card condition-card">
                  <span>Overall Condition</span>
                  <strong className={getConditionClass(summary.overall_condition)}>
                    {summary.overall_condition || "N/A"}
                  </strong>
                  <small>Based on technical signals</small>
                </div>

                <div className="technical-metric-card">
                  <span>Historical Trend</span>
                  <strong>{summary.historical_trend || "N/A"}</strong>
                  <small>
                    Price change: {formatNumber(summary.price_change_percentage)}%
                  </small>
                </div>

                <div className="technical-metric-card bullish-card">
                  <span>Bullish Signals</span>
                  <strong>{summary.bullish_signals ?? "N/A"}</strong>
                  <small>Positive indicator signals</small>
                </div>

                <div className="technical-metric-card bearish-card">
                  <span>Bearish Signals</span>
                  <strong>{summary.bearish_signals ?? "N/A"}</strong>
                  <small>Negative indicator signals</small>
                </div>

                <div className="technical-metric-card">
                  <span>Historical Volatility</span>
                  <strong>
                    {formatNumber(summary.historical_volatility)}%
                  </strong>
                  <small>Annualized 20-day volatility</small>
                </div>
              </div>
            </section>

            <section className="technical-results-section technical-condition-panel">
              <div className="technical-section-heading">
                <div>
                  <p className="technical-eyebrow">INDICATOR INTERPRETATION</p>
                  <h2>Technical Conditions</h2>
                </div>
                <span className="technical-info-icon">i</span>
              </div>

              {summary.conditions?.length > 0 ? (
                <ul className="technical-condition-list">
                  {summary.conditions.map((condition, index) => (
                    <li key={index}>
                      <span className="condition-bullet">✓</span>
                      {condition}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="technical-muted">
                  No individual technical conditions are available.
                </p>
              )}

              {summary.trend_description && (
                <div className="technical-description-item">
                  <strong>Trend interpretation</strong>
                  <p>{summary.trend_description}</p>
                </div>
              )}

              {summary.volatility_description && (
                <div className="technical-description-item">
                  <strong>Volatility interpretation</strong>
                  <p>{summary.volatility_description}</p>
                </div>
              )}
            </section>

            <section className="technical-results-section">
              <div className="technical-section-heading">
                <div>
                  <p className="technical-eyebrow">PRICE INDICATORS</p>
                  <h2>Price and Moving Averages</h2>
                  <p>
                    Compare closing prices with SMA 5, SMA 20, SMA 50,
                    EMA 12 and EMA 26.
                  </p>
                </div>
              </div>

              <div className="technical-chart-card">
                <ResponsiveContainer width="100%" height={350}>
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e9edf5" />
                    <XAxis
                      dataKey="date"
                      tick={{ fontSize: 11, fill: "#8290a5" }}
                      minTickGap={30}
                    />
                    <YAxis
                      domain={["auto", "auto"]}
                      tick={{ fontSize: 11, fill: "#8290a5" }}
                    />
                    <Tooltip />
                    <Legend />

                    <Line
                      type="monotone"
                      dataKey="close"
                      name="Closing Price"
                      stroke="#4266d5"
                      strokeWidth={2.5}
                      dot={false}
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="SMA_5"
                      name="SMA 5"
                      stroke="#16a36a"
                      dot={false}
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="SMA_20"
                      name="SMA 20"
                      stroke="#e9a23b"
                      dot={false}
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="SMA_50"
                      name="SMA 50"
                      stroke="#dc5b5b"
                      dot={false}
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="EMA_12"
                      name="EMA 12"
                      stroke="#8b5bd5"
                      dot={false}
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="EMA_26"
                      name="EMA 26"
                      stroke="#1597a8"
                      dot={false}
                      connectNulls
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="technical-results-section">
              <div className="technical-section-heading">
                <div>
                  <p className="technical-eyebrow">MOMENTUM INDICATOR</p>
                  <h2>Relative Strength Index (RSI)</h2>
                  <p>
                    RSI above 70 indicates overbought conditions.
                    RSI below 30 indicates oversold conditions.
                  </p>
                </div>
              </div>

              <div className="technical-chart-card">
                <ResponsiveContainer width="100%" height={280}>
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e9edf5" />
                    <XAxis
                      dataKey="date"
                      tick={{ fontSize: 11, fill: "#8290a5" }}
                    />
                    <YAxis
                      domain={[0, 100]}
                      tick={{ fontSize: 11, fill: "#8290a5" }}
                    />
                    <Tooltip />
                    <Legend />

                    <ReferenceLine
                      y={70}
                      stroke="#dc5b5b"
                      strokeDasharray="5 5"
                      label="Overbought 70"
                    />
                    <ReferenceLine
                      y={30}
                      stroke="#16a36a"
                      strokeDasharray="5 5"
                      label="Oversold 30"
                    />
                    <Line
                      type="monotone"
                      dataKey="RSI_14"
                      name="RSI 14"
                      stroke="#8054cc"
                      strokeWidth={2}
                      dot={false}
                      connectNulls
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="technical-results-section">
              <div className="technical-section-heading">
                <div>
                  <p className="technical-eyebrow">TREND & MOMENTUM</p>
                  <h2>MACD Indicator</h2>
                  <p>Compare the MACD line, signal line and histogram.</p>
                </div>
              </div>

              <div className="technical-chart-card">
                <ResponsiveContainer width="100%" height={280}>
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e9edf5" />
                    <XAxis
                      dataKey="date"
                      tick={{ fontSize: 11, fill: "#8290a5" }}
                    />
                    <YAxis
                      domain={["auto", "auto"]}
                      tick={{ fontSize: 11, fill: "#8290a5" }}
                    />
                    <Tooltip />
                    <Legend />
                    <ReferenceLine y={0} stroke="#8290a5" />

                    <Line
                      type="monotone"
                      dataKey="MACD"
                      name="MACD"
                      stroke="#4266d5"
                      strokeWidth={2}
                      dot={false}
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="MACD_Signal"
                      name="Signal Line"
                      stroke="#e9a23b"
                      strokeWidth={2}
                      dot={false}
                      connectNulls
                    />
                    <Line
                      type="monotone"
                      dataKey="MACD_Histogram"
                      name="MACD Histogram"
                      stroke="#16a36a"
                      dot={false}
                      connectNulls
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </section>

            <div className="technical-disclaimer">
              <strong>Research note</strong>
              <p>
                Technical indicators describe historical price behaviour.
                They do not predict future prices or guarantee investment
                outcomes. This analysis is intended for research and
                educational purposes.
              </p>
            </div>
          </>
        )}

        {!analysis && !loading && (
          <section className="technical-empty-state">
            <div className="technical-empty-icon">⌁</div>
            <h2>Your analysis will appear here</h2>
            <p>
              Enter a stock symbol and select Analyze Stock to view market
              conditions, technical indicators and interactive charts.
            </p>
          </section>
        )}

        <footer className="technical-footer">
          Market Research AI · Technical Analysis Workspace
        </footer>
      </main>
    </div>
  );
}

export default TechnicalAnalysis;
