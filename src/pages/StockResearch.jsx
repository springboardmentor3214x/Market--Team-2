
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import "./StockResearch.css";

function StockResearch() {
  const navigate = useNavigate();

  const [searchTerm, setSearchTerm] = useState("");
  const [selectedStock, setSelectedStock] = useState(null);
  const [period, setPeriod] = useState("1 Month");
  const [statement, setStatement] = useState("Income Statement");
  const [error, setError] = useState("");

  const stocks = [
    {
      symbol: "INFY",
      name: "Infosys Limited",
      exchange: "NSE",
      currency: "INR",
      sector: "Information Technology",
      industry: "IT Services",
      price: "1,520.00",
      description: "Infosys is an Indian IT services and consulting company."
    },
    {
      symbol: "TCS",
      name: "Tata Consultancy Services",
      exchange: "BSE",
      currency: "INR",
      sector: "Information Technology",
      industry: "IT Services",
      price: "3,450.00",
      description: "TCS is an Indian IT services and consulting company."
    },
    {
      symbol: "RELIANCE",
      name: "Reliance Industries",
      exchange: "NSE",
      currency: "INR",
      sector: "Energy",
      industry: "Oil and Gas",
      price: "1,280.00",
      description: "Reliance Industries operates in energy, retail and telecommunications."
    },
    {
      symbol: "AAPL",
      name: "Apple Inc.",
      exchange: "NASDAQ",
      currency: "USD",
      sector: "Technology",
      industry: "Consumer Electronics",
      price: "225.00",
      description: "Apple is an American technology company known for consumer electronics and software."
    },
    {
      symbol: "IBM",
      name: "International Business Machines",
      exchange: "NYSE",
      currency: "USD",
      sector: "Technology",
      industry: "IT Services",
      price: "210.00",
      description: "IBM provides IT services, software and cloud solutions."
    }
  ];

  const samplePrices = [
    { date: "2026-11-13", open: "1,500.00", high: "1,535.00", low: "1,490.00", close: "1,520.00", volume: "1,250,000" },
    { date: "2026-11-12", open: "1,480.00", high: "1,510.00", low: "1,470.00", close: "1,500.00", volume: "1,100,000" },
    { date: "2026-11-11", open: "1,460.00", high: "1,495.00", low: "1,450.00", close: "1,480.00", volume: "980,000" },
    { date: "2026-10-15", open: "1,430.00", high: "1,465.00", low: "1,420.00", close: "1,450.00", volume: "900,000" },
    { date: "2026-08-15", open: "1,380.00", high: "1,410.00", low: "1,370.00", close: "1,400.00", volume: "850,000" },
    { date: "2026-05-15", open: "1,300.00", high: "1,340.00", low: "1,290.00", close: "1,320.00", volume: "800,000" }
  ];

  const periodMonths = {
    "1 Month": 1,
    "3 Months": 3,
    "6 Months": 6,
    "1 Year": 12
  };

  const filteredPrices =
    selectedStock?.symbol === "INFY"
      ? samplePrices.filter((item) => {
          const recordDate = new Date(item.date);
          const latestDate = new Date("2026-11-16");
          const startDate = new Date(latestDate);

          startDate.setMonth(startDate.getMonth() - periodMonths[period]);

          return recordDate >= startDate && recordDate <= latestDate;
        })
      : [];

  const financialStatements = {
    "Income Statement": [
      { label: "Revenue", value: "₹25,000 Cr" },
      { label: "Operating Expenses", value: "₹18,000 Cr" },
      { label: "Net Income", value: "₹5,000 Cr" }
    ],
    "Balance Sheet": [
      { label: "Total Assets", value: "₹80,000 Cr" },
      { label: "Total Liabilities", value: "₹30,000 Cr" },
      { label: "Shareholders' Equity", value: "₹50,000 Cr" }
    ],
    "Cash Flow Statement": [
      { label: "Operating Cash Flow", value: "₹7,000 Cr" },
      { label: "Investing Cash Flow", value: "-₹2,000 Cr" },
      { label: "Financing Cash Flow", value: "-₹1,000 Cr" }
    ]
  };

  const unavailableStatements = ["IBM"];

  // DATA VALIDATION

  const hasMissingValues = samplePrices.some((item) =>
    Object.values(item).some(
      (value) => value === "" || value === null || value === undefined
    )
  );

  const dates = samplePrices.map((item) => item.date);
  const hasDuplicateDates = new Set(dates).size !== dates.length;

  const hasInvalidDates = samplePrices.some((item) => {
    const date = new Date(item.date);

    return (
      Number.isNaN(date.getTime()) ||
      date.toISOString().slice(0, 10) !== item.date
    );
  });

  const hasInvalidNumbers = samplePrices.some((item) =>
    ["open", "high", "low", "close", "volume"].some((key) => {
      const value = Number(String(item[key]).replace(/,/g, ""));
      return !Number.isFinite(value) || value < 0;
    })
  );

  const hasInvalidOHLC = samplePrices.some((item) => {
    const open = Number(item.open.replace(/,/g, ""));
    const high = Number(item.high.replace(/,/g, ""));
    const low = Number(item.low.replace(/,/g, ""));
    const close = Number(item.close.replace(/,/g, ""));

    return (
      high < Math.max(open, low, close) ||
      low > Math.min(open, high, close)
    );
  });

  const validationChecks = [
    { label: "Missing values", passed: !hasMissingValues },
    { label: "Duplicate dates", passed: !hasDuplicateDates },
    { label: "Date formats", passed: !hasInvalidDates },
    { label: "Numeric formats", passed: !hasInvalidNumbers },
    { label: "OHLC consistency", passed: !hasInvalidOHLC }
  ];

  const allValid = validationChecks.every((check) => check.passed);

  const handleSearch = (e) => {
    e.preventDefault();
    setError("");
    setSelectedStock(null);

    const term = searchTerm.trim().toLowerCase();

    if (!term) {
      setError("Please enter a company name or stock symbol.");
      return;
    }

    const result = stocks.find(
      (stock) =>
        stock.symbol.toLowerCase() === term ||
        stock.name.toLowerCase().includes(term)
    );

    if (result) {
      setSelectedStock(result);
    } else {
      setError("Company not found. Please enter a valid stock symbol.");
    }
  };

  const handleTechnicalAnalysis = () => {
    if (!selectedStock) {
      setError("Please select a stock first.");
      return;
    }

    if (selectedStock.symbol !== "INFY" || filteredPrices.length === 0) {
      setError(
        "Historical sample data is currently available only for INFY. Please select INFY to test the Technical Analysis Agent with Module 2 data."
      );
      return;
    }

    const historicalData = filteredPrices.map((item) => ({
      date: item.date,
      open: Number(String(item.open).replace(/,/g, "")),
      high: Number(String(item.high).replace(/,/g, "")),
      low: Number(String(item.low).replace(/,/g, "")),
      close: Number(String(item.close).replace(/,/g, "")),
      volume: Number(String(item.volume).replace(/,/g, ""))
    }));

    navigate("/technical-analysis", {
      state: {
        stock: selectedStock,
        historicalData,
        dataSource: "Module 2 Stock Research"
      }
    });
  };

  return (
    <div className="stock-research">
      <header className="research-topbar">
        <button
          className="research-back"
          onClick={() => navigate("/dashboard")}
        >
          ← Dashboard
        </button>

        <div className="research-brand">
          <span className="brand-mark">M</span>
          <span>Market Research AI</span>
        </div>

        <span className="workspace-label">Research Workspace</span>
      </header>

      <main className="research-main">
        <section className="research-heading">
          <div>
            <p className="eyebrow">MARKET INTELLIGENCE</p>
            <h1>Stock Research</h1>
            <p className="heading-description">
              Explore company information, historical prices and financial data.
            </p>
          </div>

          <div className="heading-icon">⌕</div>
        </section>

        <section className="search-panel">
          <div className="section-heading">
            <div>
              <h2>Find a company</h2>
              <p>Search using a company name or stock symbol.</p>
            </div>
            <span className="search-tag">STOCK EXPLORER</span>
          </div>

          <form className="stock-search-form" onSubmit={handleSearch}>
            <div className="search-input-wrap">
              <span className="search-symbol">⌕</span>
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Try INFY, TCS, Apple..."
                aria-label="Company name or stock symbol"
              />
            </div>

            <button type="submit" className="search-button">
              Search Company <span>→</span>
            </button>
          </form>

          {error && <div className="research-error">{error}</div>}

          <div className="popular-stocks">
            <span>POPULAR:</span>
            {stocks.map((stock) => (
              <button
                key={stock.symbol}
                type="button"
                onClick={() => {
                  setSearchTerm(stock.symbol);
                  setSelectedStock(stock);
                  setError("");
                }}
              >
                {stock.symbol}
              </button>
            ))}
          </div>
        </section>

        {selectedStock && (
          <>
            <section className="company-overview">
              <div className="company-main">
                <div className="company-avatar">
                  {selectedStock.symbol.slice(0, 1)}
                </div>

                <div>
                  <div className="company-title-row">
                    <h2>{selectedStock.name}</h2>
                    <span className="company-symbol">
                      {selectedStock.symbol}
                    </span>
                  </div>
                  <p>{selectedStock.description}</p>
                </div>
              </div>

              <div className="company-price">
                <span>Sample Reference Price</span>
                <strong>
                  {selectedStock.currency === "INR" ? "₹" : "$"}
                  {selectedStock.price}
                </strong>
                <small>{selectedStock.exchange} · {selectedStock.currency}</small>
              </div>

              <div className="company-details">
                <div>
                  <span>Sector</span>
                  <strong>{selectedStock.sector}</strong>
                </div>
                <div>
                  <span>Industry</span>
                  <strong>{selectedStock.industry}</strong>
                </div>
                <div>
                  <span>Exchange</span>
                  <strong>{selectedStock.exchange}</strong>
                </div>
                <div>
                  <span>Agents</span>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", marginTop: "4px" }}>
                    <button
                      type="button"
                      className="search-button"
                      style={{ padding: "8px 12px", fontSize: "12px" }}
                      onClick={() => navigate(`/fundamental-analysis?ticker=${encodeURIComponent(selectedStock.symbol)}`)}
                    >
                      Fundamentals →
                    </button>
                    <button
                      type="button"
                      className="search-button"
                      style={{ padding: "8px 12px", fontSize: "12px" }}
                      onClick={() => {
                        if (selectedStock.symbol === "INFY" && filteredPrices.length > 0) {
                          handleTechnicalAnalysis();
                        } else {
                          navigate("/technical-analysis", {
                            state: { stock: selectedStock }
                          });
                        }
                      }}
                    >
                      Technical Analysis →
                    </button>
                    <button
                      type="button"
                      className="search-button"
                      style={{ padding: "8px 12px", fontSize: "12px" }}
                      onClick={() => navigate(`/news-analysis?ticker=${encodeURIComponent(selectedStock.symbol)}`)}
                    >
                      News & Sentiment →
                    </button>
                    <button
                      type="button"
                      className="search-button"
                      style={{ padding: "8px 12px", fontSize: "12px" }}
                      onClick={() => navigate(`/risk-analysis?ticker=${encodeURIComponent(selectedStock.symbol)}`)}
                    >
                      Risk Analysis →
                    </button>
                  </div>
                </div>
              </div>
            </section>

            <section className="research-section">
              <div className="section-heading section-heading-responsive">
                <div>
                  <p className="eyebrow">PRICE HISTORY</p>
                  <h2>Historical Market Data</h2>
                  <p>Review available historical trading records.</p>
                </div>

                <select
                  className="period-select"
                  value={period}
                  onChange={(e) => setPeriod(e.target.value)}
                  aria-label="Select historical data period"
                >
                  {Object.keys(periodMonths).map((item) => (
                    <option key={item} value={item}>{item}</option>
                  ))}
                </select>
              </div>

              {filteredPrices.length > 0 ? (
                <div className="table-scroll">
                  <table className="research-table">
                    <thead>
                      <tr>
                        <th>Trading Date</th>
                        <th>Open</th>
                        <th>High</th>
                        <th>Low</th>
                        <th>Close</th>
                        <th>Volume</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredPrices.map((item) => (
                        <tr key={item.date}>
                          <td>{item.date}</td>
                          <td>{item.open}</td>
                          <td>{item.high}</td>
                          <td>{item.low}</td>
                          <td className="close-value">{item.close}</td>
                          <td>{item.volume}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="empty-data">
                  <span>▤</span>
                  <h3>No historical sample data available</h3>
                  <p>
                    Historical sample records are currently available only
                    for INFY.
                  </p>
                </div>
              )}

              <div className="table-footer">
                <span>{filteredPrices.length} records available</span>
                <span>Source: Illustrative Module 2 sample data</span>
              </div>

              <div className="analysis-action">
                <div>
                  <h3>Ready to analyze this stock?</h3>
                  <p>
                    Use technical indicators and trend analysis to explore
                    historical market behaviour.
                  </p>
                </div>

                <button
                  className="analysis-button"
                  onClick={handleTechnicalAnalysis}
                >
                  Open Technical Analysis <span>→</span>
                </button>
              </div>
            </section>

            <section className="research-section">
              <div className="section-heading section-heading-responsive">
                <div>
                  <p className="eyebrow">COMPANY FUNDAMENTALS</p>
                  <h2>Financial Statements</h2>
                  <p>Explore the available financial metrics.</p>
                </div>

                <select
                  className="period-select statement-select"
                  value={statement}
                  onChange={(e) => setStatement(e.target.value)}
                  aria-label="Select financial statement"
                >
                  {Object.keys(financialStatements).map((item) => (
                    <option key={item} value={item}>{item}</option>
                  ))}
                </select>
              </div>

              {unavailableStatements.includes(selectedStock.symbol) ? (
                <div className="empty-data">
                  <span>▤</span>
                  <h3>Financial data unavailable</h3>
                  <p>
                    Financial statement data is currently unavailable for
                    {` ${selectedStock.name}`}.
                  </p>
                </div>
              ) : (
                <>
                  <div className="table-scroll">
                    <table className="research-table financial-table">
                      <thead>
                        <tr>
                          <th>Financial Metric</th>
                          <th>Value</th>
                        </tr>
                      </thead>
                      <tbody>
                        {financialStatements[statement].map((item) => (
                          <tr key={item.label}>
                            <td>{item.label}</td>
                            <td className="close-value">{item.value}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <p className="sample-note">
                    These are illustrative sample values. Actual financial
                    data is not connected yet.
                  </p>
                </>
              )}
            </section>

            <section className="research-section validation-section">
              <div className="section-heading">
                <div>
                  <p className="eyebrow">DATA QUALITY</p>
                  <h2>Data Source & Validation</h2>
                  <p>Review the source information and validation checks.</p>
                </div>

                <span className={`validation-status ${allValid ? "passed" : "failed"}`}>
                  {allValid ? "✓ All checks passed" : "⚠ Checks need attention"}
                </span>
              </div>

              <div className="metadata-grid">
                <div>
                  <span>Data Provider</span>
                  <strong>Alpha Vantage (planned)</strong>
                </div>
                <div>
                  <span>Retrieved At</span>
                  <strong>Sample timestamp (demo)</strong>
                </div>
                <div>
                  <span>Latest Trading Date</span>
                  <strong>
                    {filteredPrices.length > 0
                      ? filteredPrices[0].date
                      : "No trading records available"}
                  </strong>
                </div>
              </div>

              <h3 className="validation-title">Validation Results</h3>

              <div className="validation-grid">
                {validationChecks.map((check) => (
                  <div className="validation-item" key={check.label}>
                    <span>{check.label}</span>
                    <strong className={check.passed ? "check-passed" : "check-failed"}>
                      {check.passed ? "✓ Passed" : "✕ Failed"}
                    </strong>
                  </div>
                ))}
              </div>

              <p className="sample-note">
                Validation is currently performed on illustrative sample
                data in the frontend.
              </p>
            </section>
          </>
        )}

        {!selectedStock && (
          <section className="research-empty-state">
            <div className="empty-search-icon">⌕</div>
            <h2>Start your stock research</h2>
            <p>
              Search for a company above or select one of the popular stock
              symbols to explore its available information.
            </p>
          </section>
        )}

        <footer className="research-footer">
          Market Research AI · Stock Research Workspace
        </footer>
      </main>
    </div>
  );
}

export default StockResearch;
