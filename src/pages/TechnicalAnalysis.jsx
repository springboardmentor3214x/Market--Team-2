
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

  // Receive Module 2 data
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
      // Prepare API request
      const requestBody = {
        symbol: stockSymbol,
        outputsize: "compact"
      };

      // Send Module 2 historical data when available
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
    if (value === null || value === undefined) {
      return "N/A";
    }

    return Number(value).toFixed(2);
  };

  return (
    <div className="technical-page">

      {/* Page Header */}
      <div className="technical-header">
        <div>
          <h1>Technical Analysis</h1>

          <p>
            Analyze historical stock prices, indicators and market conditions.
          </p>
        </div>

        <button
          type="button"
          onClick={() => navigate("/stock-research")}
        >
          Back to Stock Research
        </button>
      </div>

      {/* Module 2 Stock Information */}
      {stockFromModule2 && (
        <div className="technical-card">
          <h3>Selected Stock from Module 2</h3>

          <p>
            <strong>Company:</strong> {stockFromModule2.name}
          </p>

          <p>
            <strong>Symbol:</strong> {stockFromModule2.symbol}
          </p>

          <p>
            <strong>Data Source:</strong>{" "}
            {dataSourceFromModule2 || "Module 2 Stock Research"}
          </p>

          <p>
            <strong>Historical Records Received:</strong>{" "}
            {historicalDataFromModule2?.length || 0}
          </p>
        </div>
      )}

      {/* Stock Search */}
      <form className="technical-search" onSubmit={handleAnalyze}>
        <input
          type="text"
          value={symbol}
          onChange={(event) => setSymbol(event.target.value)}
          placeholder="Enter stock symbol (e.g. IBM)"
          maxLength={20}
        />

        <button type="submit" disabled={loading}>
          {loading ? "Analyzing..." : "Analyze Stock"}
        </button>
      </form>

      {/* Error Message */}
      {error && (
        <div className="technical-error">
          {error}
        </div>
      )}

      {/* Loading Message */}
      {loading && (
        <div className="technical-loading">
          Fetching stock data and calculating indicators...
        </div>
      )}

      {/* Analysis Results */}
      {analysis && summary && (
        <>

          {/* Stock Information */}
          <div className="technical-stock-info">
            <div>
              <h2>{analysis.symbol}</h2>
              <p>Data Source: {analysis.data_source}</p>
            </div>

            <div>
              <span>Latest Closing Price</span>
              <h2>{formatNumber(summary.latest_close)}</h2>
            </div>

            <div>
              <span>Historical Records</span>
              <h2>{analysis.record_count}</h2>
            </div>
          </div>

          {/* Market Summary */}
          <h2 className="technical-section-title">
            Market Condition Summary
          </h2>

          <div className="technical-summary-grid">

            <div className="technical-card">
              <span>Overall Condition</span>
              <h3>{summary.overall_condition}</h3>
            </div>

            <div className="technical-card">
              <span>Historical Trend</span>
              <h3>{summary.historical_trend}</h3>
              <p>
                {formatNumber(summary.price_change_percentage)}%
              </p>
            </div>

            <div className="technical-card">
              <span>Bullish Signals</span>
              <h3>{summary.bullish_signals}</h3>
            </div>

            <div className="technical-card">
              <span>Bearish Signals</span>
              <h3>{summary.bearish_signals}</h3>
            </div>

            <div className="technical-card">
              <span>Historical Volatility</span>
              <h3>
                {formatNumber(summary.historical_volatility)}%
              </h3>
              <p>Annualized 20-day volatility</p>
            </div>

          </div>

          {/* Technical Conditions */}
          <div className="technical-card technical-description">
            <h3>Technical Conditions</h3>

            {summary.conditions?.length > 0 ? (
              <ul>
                {summary.conditions.map((condition, index) => (
                  <li key={index}>{condition}</li>
                ))}
              </ul>
            ) : (
              <p>No technical conditions available.</p>
            )}

            <p>{summary.trend_description}</p>
            <p>{summary.volatility_description}</p>
          </div>

          {/* Moving Average Chart */}
          <h2 className="technical-section-title">
            Price and Moving Averages
          </h2>

          <div className="technical-card technical-chart-card">
            <p className="technical-chart-description">
              Closing price compared with SMA 5, SMA 20, SMA 50,
              EMA 12 and EMA 26.
            </p>

            <ResponsiveContainer width="100%" height={350}>
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />

                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 11 }}
                  minTickGap={30}
                />

                <YAxis domain={["auto", "auto"]} />

                <Tooltip />
                <Legend />

                <Line
                  type="monotone"
                  dataKey="close"
                  name="Closing Price"
                  stroke="#2563eb"
                  dot={false}
                  connectNulls
                />

                <Line
                  type="monotone"
                  dataKey="SMA_5"
                  name="SMA 5"
                  stroke="#16a34a"
                  dot={false}
                  connectNulls
                />

                <Line
                  type="monotone"
                  dataKey="SMA_20"
                  name="SMA 20"
                  stroke="#f59e0b"
                  dot={false}
                  connectNulls
                />

                <Line
                  type="monotone"
                  dataKey="SMA_50"
                  name="SMA 50"
                  stroke="#dc2626"
                  dot={false}
                  connectNulls
                />

                <Line
                  type="monotone"
                  dataKey="EMA_12"
                  name="EMA 12"
                  stroke="#9333ea"
                  dot={false}
                  connectNulls
                />

                <Line
                  type="monotone"
                  dataKey="EMA_26"
                  name="EMA 26"
                  stroke="#0891b2"
                  dot={false}
                  connectNulls
                />

              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* RSI Chart */}
          <h2 className="technical-section-title">
            Relative Strength Index (RSI)
          </h2>

          <div className="technical-card technical-chart-card">
            <p className="technical-chart-description">
              RSI above 70 indicates overbought conditions.
              RSI below 30 indicates oversold conditions.
            </p>

            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />

                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 11 }}
                />

                <YAxis domain={[0, 100]} />

                <Tooltip />
                <Legend />

                <ReferenceLine
                  y={70}
                  stroke="#dc2626"
                  strokeDasharray="5 5"
                  label="Overbought 70"
                />

                <ReferenceLine
                  y={30}
                  stroke="#16a34a"
                  strokeDasharray="5 5"
                  label="Oversold 30"
                />

                <Line
                  type="monotone"
                  dataKey="RSI_14"
                  name="RSI 14"
                  stroke="#7c3aed"
                  dot={false}
                  connectNulls
                />

              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* MACD Chart */}
          <h2 className="technical-section-title">
            MACD Indicator
          </h2>

          <div className="technical-card technical-chart-card">
            <p className="technical-chart-description">
              MACD line, signal line and histogram.
            </p>

            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />

                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 11 }}
                />

                <YAxis domain={["auto", "auto"]} />

                <Tooltip />
                <Legend />

                <ReferenceLine y={0} stroke="#64748b" />

                <Line
                  type="monotone"
                  dataKey="MACD"
                  name="MACD"
                  stroke="#2563eb"
                  dot={false}
                  connectNulls
                />

                <Line
                  type="monotone"
                  dataKey="MACD_Signal"
                  name="Signal Line"
                  stroke="#f59e0b"
                  dot={false}
                  connectNulls
                />

                <Line
                  type="monotone"
                  dataKey="MACD_Histogram"
                  name="MACD Histogram"
                  stroke="#16a34a"
                  dot={false}
                  connectNulls
                />

              </LineChart>
            </ResponsiveContainer>
          </div>

        </>
      )}

    </div>
  );
}

export default TechnicalAnalysis;
