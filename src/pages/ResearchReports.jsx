import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  FileCode2,
  FileText,
  RefreshCw,
  Search,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import api from "../services/api";
import "./ResearchReports.css";

const ALL_AGENTS = [
  { id: "fundamental", label: "Fundamental" },
  { id: "technical", label: "Technical" },
  { id: "news", label: "News & Sentiment" },
  { id: "risk", label: "Risk" },
];

const AGENT_ORDER = ["fundamental", "technical", "news", "risk"];

function safeHttpUrl(url) {
  if (!url || typeof url !== "string") return null;
  try {
    const parsed = new URL(url);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.href;
    }
  } catch {
    return null;
  }
  return null;
}

function fmtNum(val, decimals = 2, suffix = "") {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) {
    return "N/A";
  }
  return `${Number(val).toLocaleString("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}${suffix}`;
}

function fmtMoney(val, currency) {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) {
    return "N/A";
  }
  const num = Number(val);
  const abs = Math.abs(num);
  let scaled;
  if (abs >= 1e12) scaled = `${(num / 1e12).toFixed(2)}T`;
  else if (abs >= 1e9) scaled = `${(num / 1e9).toFixed(2)}B`;
  else if (abs >= 1e6) scaled = `${(num / 1e6).toFixed(2)}M`;
  else scaled = num.toLocaleString("en-IN", { maximumFractionDigits: 2 });
  return currency ? `${currency} ${scaled}` : scaled;
}

function fmtTimestamp(ts) {
  if (!ts) return "Unavailable";
  const dt = new Date(ts);
  if (Number.isNaN(dt.getTime())) return String(ts);
  return dt.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function signalTone(signal) {
  const s = String(signal || "").toUpperCase();
  if (
    s.includes("STRONG") ||
    s.includes("BULLISH") ||
    s.includes("POSITIVE") ||
    s === "LOW" ||
    s === "COMPLETED"
  ) {
    return "positive";
  }
  if (
    s.includes("WEAK") ||
    s.includes("BEARISH") ||
    s.includes("NEGATIVE") ||
    s.includes("HIGH") ||
    s === "FAILED"
  ) {
    return "negative";
  }
  if (s.includes("MIXED") || s.includes("MODERATE") || s.includes("PARTIAL")) {
    return "warning";
  }
  return "neutral";
}

function formatLabel(val) {
  if (!val) return "N/A";
  return String(val)
    .replaceAll("_", " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function extractFilename(headers, fallback) {
  const dispo = headers?.["content-disposition"] || "";
  const match = dispo.match(/filename="?([^";]+)"?/i);
  return match?.[1] || fallback;
}

function ResearchReports() {
  const [searchParams, setSearchParams] = useSearchParams();

  const [reportsList, setReportsList] = useState([]);
  const [listLoading, setListLoading] = useState(true);
  const [listSearch, setListSearch] = useState("");

  const [activeReport, setActiveReport] = useState(null);
  const [reportLoading, setReportLoading] = useState(false);

  const [ticker, setTicker] = useState("INFY");
  const [market, setMarket] = useState("NSE");
  const [period, setPeriod] = useState("6mo");
  const [selectedAgents, setSelectedAgents] = useState(AGENT_ORDER);
  const [generating, setGenerating] = useState(false);
  const [downloading, setDownloading] = useState("");
  const [error, setError] = useState("");

  const fetchReportsList = useCallback(async () => {
    try {
      setListLoading(true);
      const res = await api.get("/reports");
      setReportsList(Array.isArray(res.data) ? res.data : []);
    } catch {
      setError("Unable to load saved research reports. Check backend connection and login.");
    } finally {
      setListLoading(false);
    }
  }, []);

  const openReport = useCallback(
    async (identifier, updateUrl = true) => {
      if (!identifier) return;
      try {
        setReportLoading(true);
        setError("");
        const res = await api.get(`/reports/${identifier}`);
        setActiveReport(res.data);
        if (updateUrl && res.data?.report_id) {
          setSearchParams({ report_id: res.data.report_id }, { replace: true });
        }
      } catch (err) {
        const detail = err.response?.data?.detail;
        setError(
          typeof detail === "string"
            ? detail
            : "Unable to load the selected research report."
        );
      } finally {
        setReportLoading(false);
      }
    },
    [setSearchParams]
  );

  useEffect(() => {
    fetchReportsList();
  }, [fetchReportsList]);

  useEffect(() => {
    const initialId = searchParams.get("report_id") || searchParams.get("task_id");
    if (initialId) {
      openReport(initialId, false);
    }
    // Only react on initial query navigation
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const filteredReports = useMemo(() => {
    const term = listSearch.trim().toLowerCase();
    if (!term) return reportsList;
    return reportsList.filter(
      (item) =>
        item.ticker?.toLowerCase().includes(term) ||
        item.company_name?.toLowerCase().includes(term) ||
        item.market?.toLowerCase().includes(term)
    );
  }, [reportsList, listSearch]);

  const toggleAgent = (agentId) => {
    setSelectedAgents((prev) =>
      prev.includes(agentId)
        ? prev.filter((item) => item !== agentId)
        : AGENT_ORDER.filter((item) => item === agentId || prev.includes(item))
    );
  };

  const handleGenerate = async (e) => {
    e.preventDefault();
    if (!ticker.trim()) {
      setError("Please enter a stock ticker symbol.");
      return;
    }
    if (!selectedAgents.length) {
      setError("Select at least one analysis agent.");
      return;
    }

    setGenerating(true);
    setError("");

    try {
      const res = await api.post("/reports/generate", {
        ticker: ticker.trim().toUpperCase(),
        market,
        period,
        agents: selectedAgents,
        use_llm: true,
      });
      setActiveReport(res.data);
      if (res.data?.report_id) {
        setSearchParams({ report_id: res.data.report_id }, { replace: true });
      }
      await fetchReportsList();
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(
        typeof detail === "string"
          ? detail
          : "Unable to generate research report. Please try again."
      );
    } finally {
      setGenerating(false);
    }
  };

  const handleDownload = async (format) => {
    const targetId = activeReport?.report_id || activeReport?.task_id;
    if (!targetId) return;

    setDownloading(format);
    setError("");
    try {
      const res = await api.get(`/reports/${targetId}/download`, {
        params: { format },
        responseType: "blob",
      });
      const ext = format === "pdf" ? "pdf" : "md";
      const safeTicker =
        activeReport?.report?.company_overview?.ticker || "STOCK";
      const filename = extractFilename(
        res.headers,
        `${safeTicker}_research_report.${ext}`
      );
      const blobUrl = window.URL.createObjectURL(res.data);
      const anchor = document.createElement("a");
      anchor.href = blobUrl;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.URL.revokeObjectURL(blobUrl);
    } catch {
      setError(`Unable to download ${format.toUpperCase()} report. Please retry.`);
    } finally {
      setDownloading("");
    }
  };

  const handleDelete = async (e, reportId) => {
    e.stopPropagation();
    if (!reportId) return;
    if (!window.confirm("Delete this saved research report?")) return;

    try {
      await api.delete(`/reports/${reportId}`);
      setReportsList((prev) => prev.filter((item) => item.report_id !== reportId));
      if (activeReport?.report_id === reportId) {
        setActiveReport(null);
        setSearchParams({}, { replace: true });
      }
    } catch {
      setError("Failed to delete the selected report.");
    }
  };

  const doc = activeReport?.report;
  const ov = doc?.company_overview;
  const fund = doc?.fundamental_analysis;
  const tech = doc?.technical_analysis;
  const news = doc?.news_and_sentiment;
  const risk = doc?.risk_assessment;
  const conf = doc?.conflicting_findings;
  const srcSec = doc?.sources_and_limitations;

  const techChartData = useMemo(() => {
    const raw = tech?.series;
    if (!Array.isArray(raw)) return [];
    return raw.map((row) => ({
      date: String(row.date || "").slice(5, 10) || String(row.date || ""),
      fullDate: String(row.date || "").slice(0, 10),
      close: row.close ?? null,
      volume: row.volume ?? null,
      SMA_20: row.SMA_20 ?? null,
      SMA_50: row.SMA_50 ?? null,
      EMA_12: row.EMA_12 ?? null,
      RSI_14: row.RSI_14 ?? null,
      MACD: row.MACD ?? null,
      MACD_Signal: row.MACD_Signal ?? null,
      MACD_Histogram: row.MACD_Histogram ?? null,
    }));
  }, [tech?.series]);

  const sentimentTotal = Math.max(
    1,
    (news?.positive_count || 0) +
      (news?.neutral_count || 0) +
      (news?.negative_count || 0)
  );

  return (
    <div className="reports-page">
      <header className="reports-topbar">
        <div className="reports-topbar-left">
          <span className="reports-eyebrow">MODULE 8 · RESEARCH REPORTS</span>
          <h1>AI-Powered Stock Research Reports</h1>
          <p>
            Comprehensive multi-agent reports with verified metrics, charts, source links,
            conflicting findings, and PDF / Markdown downloads.
          </p>
        </div>
        <div className="reports-topbar-actions">
          <Link to="/supervisor-research" className="reports-nav-link secondary">
            Supervisor Workspace
          </Link>
          <Link to="/dashboard" className="reports-nav-link">
            <ArrowLeft size={16} /> Dashboard
          </Link>
        </div>
      </header>

      {error && (
        <div className="reports-error-banner" role="alert">
          <AlertTriangle size={18} />
          <span>{error}</span>
          <button type="button" onClick={() => setError("")} aria-label="Dismiss">
            ×
          </button>
        </div>
      )}

      <div className="reports-layout">
        {/* Left Sidebar: Generator + Saved Reports */}
        <aside className="reports-sidebar">
          <section className="reports-card reports-generator-card">
            <h2>Generate New Report</h2>
            <p className="reports-muted">
              Runs the LangGraph Supervisor across selected agents and saves a complete
              structured report.
            </p>
            <form onSubmit={handleGenerate} className="reports-form">
              <label>
                Stock Ticker
                <input
                  value={ticker}
                  onChange={(e) => setTicker(e.target.value)}
                  placeholder="e.g. INFY, TCS, AAPL"
                  maxLength={20}
                  required
                />
              </label>
              <div className="reports-form-row">
                <label>
                  Market
                  <select value={market} onChange={(e) => setMarket(e.target.value)}>
                    <option value="AUTO">Auto</option>
                    <option value="NSE">NSE</option>
                    <option value="BSE">BSE</option>
                    <option value="NASDAQ">NASDAQ</option>
                    <option value="NYSE">NYSE</option>
                  </select>
                </label>
                <label>
                  Period
                  <select value={period} onChange={(e) => setPeriod(e.target.value)}>
                    <option value="1mo">1 Month</option>
                    <option value="3mo">3 Months</option>
                    <option value="6mo">6 Months</option>
                    <option value="1y">1 Year</option>
                    <option value="2y">2 Years</option>
                  </select>
                </label>
              </div>
              <div className="reports-agent-selector">
                <span>Included Agents</span>
                <div className="reports-chips">
                  {ALL_AGENTS.map((ag) => {
                    const checked = selectedAgents.includes(ag.id);
                    return (
                      <label
                        key={ag.id}
                        className={`reports-chip ${checked ? "active" : ""}`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleAgent(ag.id)}
                        />
                        {ag.label}
                      </label>
                    );
                  })}
                </div>
              </div>
              <button
                type="submit"
                className="reports-primary-btn"
                disabled={generating || !ticker.trim() || !selectedAgents.length}
              >
                {generating ? "Generating Report..." : "Generate Full Report"}
              </button>
            </form>
          </section>

          <section className="reports-card reports-list-card">
            <div className="reports-list-header">
              <h2>Saved Reports ({reportsList.length})</h2>
              <button
                type="button"
                className="reports-icon-btn"
                onClick={fetchReportsList}
                disabled={listLoading}
                title="Refresh reports"
              >
                <RefreshCw size={15} className={listLoading ? "spin" : ""} />
              </button>
            </div>

            <div className="reports-search-box">
              <Search size={15} />
              <input
                type="text"
                placeholder="Filter by ticker or company..."
                value={listSearch}
                onChange={(e) => setListSearch(e.target.value)}
              />
            </div>

            {listLoading ? (
              <p className="reports-muted reports-center">Loading saved reports...</p>
            ) : filteredReports.length === 0 ? (
              <p className="reports-muted reports-center">
                No saved reports yet. Generate one above or from Full Market Research.
              </p>
            ) : (
              <div className="reports-history-list">
                {filteredReports.map((item) => {
                  const isActive = activeReport?.report_id === item.report_id;
                  return (
                    <div
                      key={item.report_id}
                      role="button"
                      tabIndex={0}
                      className={`reports-history-item ${isActive ? "selected" : ""}`}
                      onClick={() => openReport(item.report_id)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          openReport(item.report_id);
                        }
                      }}
                    >
                      <div className="reports-history-top">
                        <strong>{item.ticker}</strong>
                        <span className={`reports-pill ${signalTone(item.workflow_status)}`}>
                          {item.workflow_status}
                        </span>
                      </div>
                      <div className="reports-history-name">{item.company_name}</div>
                      <div className="reports-history-meta">
                        <span>
                          {item.market} · {item.period}
                        </span>
                        {item.conflicts_count > 0 && (
                          <span className="reports-conflict-tag">
                            {item.conflicts_count} conflict{item.conflicts_count > 1 ? "s" : ""}
                          </span>
                        )}
                      </div>
                      <div className="reports-history-bottom">
                        <small>{fmtTimestamp(item.created_at)}</small>
                        <button
                          type="button"
                          className="reports-delete-btn"
                          onClick={(e) => handleDelete(e, item.report_id)}
                          title="Delete report"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </aside>

        {/* Main Report Canvas */}
        <main className="reports-main">
          {reportLoading || generating ? (
            <div className="reports-card reports-empty-state">
              <div className="reports-spinner" />
              <h3>
                {generating
                  ? "Building Your Complete Research Report..."
                  : "Loading Research Report..."}
              </h3>
              <p>
                {generating
                  ? "Collecting validated outputs from Fundamental, Technical, News, and Risk agents."
                  : "Retrieving structured Sections A–G from the database."}
              </p>
            </div>
          ) : !doc ? (
            <div className="reports-card reports-empty-state">
              <FileText size={42} className="reports-empty-icon" />
              <h3>Select or Generate a Research Report</h3>
              <p>
                Choose any saved report from the sidebar or generate a new full-coverage report
                for stocks like <strong>INFY</strong>, <strong>TCS</strong>, or{" "}
                <strong>AAPL</strong>.
              </p>
            </div>
          ) : (
            <article className="reports-document">
              {/* Hero Banner */}
              <section className="reports-hero">
                <div className="reports-hero-info">
                  <span className="reports-hero-eyebrow">
                    MODULE 8 · CONSOLIDATED EQUITY RESEARCH REPORT
                  </span>
                  <h2>
                    {ov.company_name} <span>({ov.ticker})</span>
                  </h2>
                  <div className="reports-hero-meta">
                    <span>{ov.exchange || ov.market}</span>
                    <span>Period: {ov.analysis_period}</span>
                    <span>
                      <Clock size={13} /> {fmtTimestamp(srcSec.report_generated_at)}
                    </span>
                    <span className={`reports-pill ${signalTone(doc.workflow_status)}`}>
                      {doc.workflow_status}
                    </span>
                    <span className="reports-pill neutral">
                      {formatLabel(doc.report_completeness)}
                    </span>
                  </div>
                </div>
                <div className="reports-download-bar">
                  <button
                    type="button"
                    className="reports-download-btn pdf"
                    onClick={() => handleDownload("pdf")}
                    disabled={!!downloading}
                  >
                    <Download size={16} />
                    {downloading === "pdf" ? "Preparing PDF..." : "Download PDF"}
                  </button>
                  <button
                    type="button"
                    className="reports-download-btn md"
                    onClick={() => handleDownload("markdown")}
                    disabled={!!downloading}
                  >
                    <FileCode2 size={16} />
                    {downloading === "markdown" ? "Preparing MD..." : "Download Markdown"}
                  </button>
                </div>
              </section>

              {/* 4-Agent Signal Scorecard */}
              <section className="reports-scorecard">
                {[
                  ["Fundamental", conf.signal_matrix?.fundamental],
                  ["Technical", conf.signal_matrix?.technical],
                  ["News Sentiment", conf.signal_matrix?.news],
                  ["Risk Level", conf.signal_matrix?.risk],
                ].map(([label, value]) => (
                  <div className={`reports-score-tile ${signalTone(value)}`} key={label}>
                    <span>{label}</span>
                    <strong>{value || "N/A"}</strong>
                  </div>
                ))}
              </section>

              {/* Executive Summary */}
              <section className="reports-exec-summary">
                <div className="reports-exec-header">
                  <h3>Executive Summary</h3>
                  <small>Narrative Engine: {doc.narrative_engine}</small>
                </div>
                <p>{doc.executive_summary}</p>
              </section>

              {/* Section A: Company Overview */}
              <section className="reports-card reports-section">
                <h3 className="reports-section-heading">A. Company Overview</h3>
                <div className="reports-kv-grid">
                  <div><span>Company Name</span><strong>{ov.company_name}</strong></div>
                  <div><span>Ticker Symbol</span><strong>{ov.yf_symbol || ov.ticker}</strong></div>
                  <div><span>Exchange / Market</span><strong>{ov.exchange || ov.market}</strong></div>
                  <div><span>Sector</span><strong>{ov.sector || "Unavailable"}</strong></div>
                  <div><span>Industry</span><strong>{ov.industry || "Unavailable"}</strong></div>
                  <div><span>Currency</span><strong>{ov.currency || "N/A"}</strong></div>
                  <div><span>Market Cap</span><strong>{fmtMoney(ov.market_cap, ov.currency)}</strong></div>
                  <div><span>Analysis Period</span><strong>{ov.analysis_period}</strong></div>
                  <div>
                    <span>Price Date Range</span>
                    <strong>
                      {ov.price_date_start && ov.price_date_end
                        ? `${ov.price_date_start} to ${ov.price_date_end}`
                        : "Unavailable"}
                    </strong>
                  </div>
                  <div><span>Trading Days</span><strong>{ov.trading_days_count ?? "N/A"}</strong></div>
                </div>
                {ov.description ? (
                  <p className="reports-prose reports-mt">{ov.description}</p>
                ) : (
                  <p className="reports-caveat reports-mt">
                    Company business description is unavailable from the retrieved profile source.
                  </p>
                )}
                {safeHttpUrl(ov.website) && (
                  <a
                    href={safeHttpUrl(ov.website)}
                    target="_blank"
                    rel="noreferrer"
                    className="reports-ext-link reports-mt-sm"
                  >
                    {ov.website} <ExternalLink size={13} />
                  </a>
                )}
              </section>

              {/* Section B: Fundamental Analysis */}
              <section className="reports-card reports-section">
                <div className="reports-section-title-row">
                  <h3 className="reports-section-heading">B. Fundamental Analysis</h3>
                  <span className={`reports-pill ${fund.available ? signalTone(fund.signal) : "neutral"}`}>
                    {fund.available ? fund.signal || "AVAILABLE" : fund.status}
                  </span>
                </div>
                <p className="reports-prose">{fund.narrative}</p>
                {fund.available && (
                  <>
                    <div className="reports-kv-grid reports-mt">
                      <div><span>Revenue</span><strong>{fmtMoney(fund.revenue, fund.currency)}</strong></div>
                      <div><span>Net Income</span><strong>{fmtMoney(fund.net_income, fund.currency)}</strong></div>
                      <div><span>Revenue Growth</span><strong>{fmtNum(fund.revenue_growth_pct, 2, "%")}</strong></div>
                      <div><span>Earnings Growth</span><strong>{fmtNum(fund.earnings_growth_pct, 2, "%")}</strong></div>
                      <div><span>Net Profit Margin</span><strong>{fmtNum(fund.net_margin_pct, 2, "%")}</strong></div>
                      <div><span>ROE</span><strong>{fmtNum(fund.roe, 2, "%")}</strong></div>
                      <div><span>P/E Ratio</span><strong>{fmtNum(fund.pe_ratio)}</strong></div>
                      <div><span>P/B Ratio</span><strong>{fmtNum(fund.pb_ratio)}</strong></div>
                      <div><span>Total Assets</span><strong>{fmtMoney(fund.total_assets, fund.currency)}</strong></div>
                      <div><span>Total Debt</span><strong>{fmtMoney(fund.total_debt, fund.currency)}</strong></div>
                      <div><span>Debt / Assets</span><strong>{fmtNum(fund.debt_to_assets, 4)}</strong></div>
                      <div><span>Debt / Equity</span><strong>{fmtNum(fund.debt_to_equity, 4)}</strong></div>
                      <div><span>Asset Turnover</span><strong>{fmtNum(fund.asset_turnover, 4)}</strong></div>
                      <div><span>Reporting Period</span><strong>{fund.reporting_period || "N/A"}</strong></div>
                    </div>
                    {fund.historical_comparison && (
                      <div className="reports-subblock">
                        <h4>Historical Financial Performance</h4>
                        <p>{fund.historical_comparison}</p>
                      </div>
                    )}
                    {fund.peer_comparison && (
                      <div className="reports-subblock">
                        <h4>Peer Comparison</h4>
                        <p>{fund.peer_comparison}</p>
                      </div>
                    )}
                    {fund.threshold_basis && (
                      <p className="reports-caveat">{fund.threshold_basis}</p>
                    )}
                  </>
                )}
              </section>

              {/* Section C: Technical Analysis */}
              <section className="reports-card reports-section">
                <div className="reports-section-title-row">
                  <h3 className="reports-section-heading">C. Technical Analysis</h3>
                  <span className={`reports-pill ${tech.available ? signalTone(tech.signal) : "neutral"}`}>
                    {tech.available ? formatLabel(tech.signal) : tech.status}
                  </span>
                </div>
                <p className="reports-prose">{tech.narrative}</p>
                {tech.available && (
                  <>
                    <div className="reports-kv-grid reports-mt">
                      <div><span>SMA (Primary / 20)</span><strong>{fmtNum(tech.sma)}</strong></div>
                      <div><span>SMA (5)</span><strong>{fmtNum(tech.sma_5)}</strong></div>
                      <div><span>SMA (50)</span><strong>{fmtNum(tech.sma_50)}</strong></div>
                      <div><span>EMA (12)</span><strong>{fmtNum(tech.ema)}</strong></div>
                      <div><span>RSI (14)</span><strong>{fmtNum(tech.rsi)}</strong></div>
                      <div><span>MACD (12, 26)</span><strong>{fmtNum(tech.macd, 4)}</strong></div>
                      <div><span>MACD Signal</span><strong>{fmtNum(tech.macd_signal, 4)}</strong></div>
                      <div><span>MACD Histogram</span><strong>{fmtNum(tech.macd_histogram, 4)}</strong></div>
                      <div><span>Historical Volatility</span><strong>{fmtNum(tech.historical_volatility, 2, "%")}</strong></div>
                      {tech.trend_summary?.period_change_pct !== null &&
                        tech.trend_summary?.period_change_pct !== undefined && (
                          <div>
                            <span>Period Change</span>
                            <strong>{fmtNum(tech.trend_summary.period_change_pct, 2, "%")}</strong>
                          </div>
                        )}
                      {tech.trend_summary?.period_high !== null &&
                        tech.trend_summary?.period_high !== undefined && (
                          <div>
                            <span>Period High / Low</span>
                            <strong>
                              {fmtNum(tech.trend_summary.period_high)} /{" "}
                              {fmtNum(tech.trend_summary.period_low)}
                            </strong>
                          </div>
                        )}
                    </div>

                    {techChartData.length >= 2 && (
                      <div className="reports-charts">
                        <div className="reports-chart-box">
                          <h4>Historical Closing Price &amp; Moving Averages</h4>
                          <ResponsiveContainer width="100%" height={260}>
                            <LineChart data={techChartData}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                              <YAxis domain={["auto", "auto"]} tick={{ fontSize: 11 }} />
                              <Tooltip />
                              <Legend />
                              <Line type="monotone" dataKey="close" name="Close" stroke="#101c35" dot={false} strokeWidth={2} />
                              <Line type="monotone" dataKey="SMA_20" name="SMA(20)" stroke="#0d9488" dot={false} strokeWidth={1.6} />
                              <Line type="monotone" dataKey="EMA_12" name="EMA(12)" stroke="#5276e8" dot={false} strokeDasharray="4 3" strokeWidth={1.5} />
                              <Line type="monotone" dataKey="SMA_50" name="SMA(50)" stroke="#d97706" dot={false} strokeDasharray="6 3" strokeWidth={1.5} />
                            </LineChart>
                          </ResponsiveContainer>
                        </div>

                        <div className="reports-chart-grid-2">
                          <div className="reports-chart-box">
                            <h4>RSI (14) — Momentum Oscillator</h4>
                            <ResponsiveContainer width="100%" height={210}>
                              <LineChart data={techChartData}>
                                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                                <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                                <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} />
                                <Tooltip />
                                <ReferenceLine y={70} stroke="#dc2626" strokeDasharray="4 4" label={{ value: "70", position: "right", fontSize: 10 }} />
                                <ReferenceLine y={30} stroke="#16a34a" strokeDasharray="4 4" label={{ value: "30", position: "right", fontSize: 10 }} />
                                <Line type="monotone" dataKey="RSI_14" name="RSI(14)" stroke="#5276e8" dot={false} strokeWidth={1.8} />
                              </LineChart>
                            </ResponsiveContainer>
                          </div>

                          <div className="reports-chart-box">
                            <h4>MACD (12, 26, 9)</h4>
                            <ResponsiveContainer width="100%" height={210}>
                              <ComposedChart data={techChartData}>
                                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                                <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                                <YAxis tick={{ fontSize: 10 }} />
                                <Tooltip />
                                <ReferenceLine y={0} stroke="#94a3b8" />
                                <Bar dataKey="MACD_Histogram" name="Histogram">
                                  {techChartData.map((entry, idx) => (
                                    <Cell
                                      key={idx}
                                      fill={(entry.MACD_Histogram ?? 0) >= 0 ? "#16a34a" : "#dc2626"}
                                      fillOpacity={0.45}
                                    />
                                  ))}
                                </Bar>
                                <Line type="monotone" dataKey="MACD" name="MACD" stroke="#101c35" dot={false} strokeWidth={1.7} />
                                <Line type="monotone" dataKey="MACD_Signal" name="Signal" stroke="#d97706" dot={false} strokeDasharray="4 3" strokeWidth={1.5} />
                              </ComposedChart>
                            </ResponsiveContainer>
                          </div>
                        </div>

                        {techChartData.some((row) => row.volume !== null && Number(row.volume) > 0) && (
                          <div className="reports-chart-box">
                            <h4>Trading Volume</h4>
                            <ResponsiveContainer width="100%" height={190}>
                              <BarChart data={techChartData}>
                                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                                <YAxis
                                  tick={{ fontSize: 11 }}
                                  tickFormatter={(v) =>
                                    v >= 1e6
                                      ? `${(v / 1e6).toFixed(1)}M`
                                      : v >= 1e3
                                      ? `${(v / 1e3).toFixed(0)}K`
                                      : String(v)
                                  }
                                />
                                <Tooltip
                                  formatter={(value) => [
                                    Number(value).toLocaleString("en-IN"),
                                    "Volume",
                                  ]}
                                />
                                <Bar dataKey="volume" name="Volume" fill="#0d9488" fillOpacity={0.65} />
                              </BarChart>
                            </ResponsiveContainer>
                          </div>
                        )}
                      </div>
                    )}
                    <p className="reports-caveat">{tech.caveat}</p>
                  </>
                )}
              </section>

              {/* Section D: News & Sentiment Summary */}
              <section className="reports-card reports-section">
                <div className="reports-section-title-row">
                  <h3 className="reports-section-heading">D. News and Sentiment Summary</h3>
                  <span className={`reports-pill ${news.available ? signalTone(news.overall_sentiment) : "neutral"}`}>
                    {news.available ? formatLabel(news.overall_sentiment) : news.status}
                  </span>
                </div>
                <p className="reports-prose">{news.narrative}</p>
                {news.available && (
                  <>
                    <div className="reports-sentiment-bar-wrap">
                      <div className="reports-sentiment-bar">
                        <div
                          className="seg pos"
                          style={{ width: `${((news.positive_count || 0) / sentimentTotal) * 100}%` }}
                        />
                        <div
                          className="seg neu"
                          style={{ width: `${((news.neutral_count || 0) / sentimentTotal) * 100}%` }}
                        />
                        <div
                          className="seg neg"
                          style={{ width: `${((news.negative_count || 0) / sentimentTotal) * 100}%` }}
                        />
                      </div>
                      <div className="reports-sentiment-legend">
                        <span className="pos">Positive: {news.positive_count}</span>
                        <span className="neu">Neutral: {news.neutral_count}</span>
                        <span className="neg">Negative: {news.negative_count}</span>
                        <span>Official: {news.official_announcements_count}</span>
                        <span>Reports: {news.news_reports_count}</span>
                      </div>
                    </div>

                    {news.corporate_events?.length > 0 && (
                      <div className="reports-subblock">
                        <h4>Key Corporate Events &amp; Announcements</h4>
                        <div className="reports-events-grid">
                          {news.corporate_events.map((ev, idx) => {
                            const href = safeHttpUrl(ev.url);
                            return (
                              <div className="reports-event-card" key={idx}>
                                <div className="reports-event-badges">
                                  <span className="reports-pill neutral">{ev.event_type}</span>
                                  <span className={`reports-pill ${signalTone(ev.sentiment)}`}>
                                    {ev.sentiment}
                                  </span>
                                  <small>{ev.published_at?.slice(0, 10)}</small>
                                </div>
                                <h5>
                                  {href ? (
                                    <a href={href} target="_blank" rel="noreferrer">
                                      {ev.headline} <ExternalLink size={12} />
                                    </a>
                                  ) : (
                                    ev.headline
                                  )}
                                </h5>
                                {ev.summary && <p>{ev.summary}</p>}
                                {ev.relevance_explanation && (
                                  <p className="reports-event-rel">
                                    <strong>Relevance:</strong> {ev.relevance_explanation}
                                  </p>
                                )}
                                <small className="reports-muted">
                                  Source: {ev.source} {ev.is_official ? "(Official)" : ""}
                                </small>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}

                    {news.articles?.length > 0 && (
                      <div className="reports-subblock">
                        <h4>Recent Financial News</h4>
                        <div className="reports-table-wrap">
                          <table className="reports-table">
                            <thead>
                              <tr>
                                <th>Date</th>
                                <th>Headline &amp; Summary</th>
                                <th>Source</th>
                                <th>Sentiment</th>
                              </tr>
                            </thead>
                            <tbody>
                              {news.articles.map((art, idx) => {
                                const href = safeHttpUrl(art.url);
                                return (
                                  <tr key={idx}>
                                    <td className="nowrap">{art.published_at?.slice(0, 10)}</td>
                                    <td>
                                      {href ? (
                                        <a href={href} target="_blank" rel="noreferrer" className="reports-ext-link">
                                          {art.headline}
                                        </a>
                                      ) : (
                                        <strong>{art.headline}</strong>
                                      )}
                                      {art.summary && <div className="reports-cell-sub">{art.summary}</div>}
                                    </td>
                                    <td>
                                      {art.source}
                                      {art.is_official && (
                                        <span className="reports-official-tag">Official</span>
                                      )}
                                    </td>
                                    <td>
                                      <span className={`reports-pill ${signalTone(art.sentiment)}`}>
                                        {art.sentiment || "neutral"}
                                      </span>
                                    </td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}
                    <p className="reports-caveat">{news.disclaimer}</p>
                  </>
                )}
              </section>

              {/* Section E: Risk Assessment */}
              <section className="reports-card reports-section">
                <div className="reports-section-title-row">
                  <h3 className="reports-section-heading">E. Risk Assessment</h3>
                  <span className={`reports-pill ${risk.available ? signalTone(risk.risk_level) : "neutral"}`}>
                    {risk.available ? formatLabel(risk.risk_level) : risk.status}
                  </span>
                </div>
                <p className="reports-prose">{risk.narrative}</p>
                {risk.available && (
                  <>
                    <div className="reports-kv-grid reports-mt">
                      <div><span>Overall Risk Level</span><strong>{formatLabel(risk.risk_level)}</strong></div>
                      <div><span>Annualized Volatility</span><strong>{fmtNum(risk.historical_volatility, 2, "%")}</strong></div>
                      <div><span>Maximum Drawdown</span><strong>{fmtNum(risk.maximum_drawdown_pct, 2, "%")}</strong></div>
                      <div><span>Observations Count</span><strong>{risk.observations_count ?? "N/A"}</strong></div>
                    </div>
                    <div className="reports-risk-lists">
                      {risk.financial_risks?.length > 0 && (
                        <div>
                          <h4>Financial Risks</h4>
                          <ul>{risk.financial_risks.map((item, i) => <li key={i}>{item}</li>)}</ul>
                        </div>
                      )}
                      {risk.sector_risks?.length > 0 && (
                        <div>
                          <h4>Industry &amp; Sector Risks</h4>
                          <ul>{risk.sector_risks.map((item, i) => <li key={i}>{item}</li>)}</ul>
                        </div>
                      )}
                    </div>
                    {risk.alternative_scenarios?.length > 0 && (
                      <div className="reports-subblock">
                        <h4>Alternative Scenarios</h4>
                        <ul>{risk.alternative_scenarios.map((item, i) => <li key={i}>{item}</li>)}</ul>
                      </div>
                    )}
                    {risk.risk_basis && <p className="reports-caveat">{risk.risk_basis}</p>}
                  </>
                )}
              </section>

              {/* Section F: Conflicting Findings */}
              <section className={`reports-card reports-section reports-conflicts ${conf.has_conflicts ? "has-conflicts" : ""}`}>
                <div className="reports-section-title-row">
                  <h3 className="reports-section-heading">
                    {conf.has_conflicts ? (
                      <ShieldAlert size={18} className="inline-icon amber" />
                    ) : (
                      <CheckCircle2 size={18} className="inline-icon teal" />
                    )}
                    {" "}F. Conflicting Findings
                  </h3>
                  <span className={`reports-pill ${conf.has_conflicts ? "warning" : "neutral"}`}>
                    {conf.has_conflicts
                      ? `${conf.total_conflicts} conflict${conf.total_conflicts > 1 ? "s" : ""}`
                      : "No conflicts detected"}
                  </span>
                </div>
                <p className="reports-prose">{conf.explanation}</p>

                <div className="reports-table-wrap reports-mt">
                  <table className="reports-table">
                    <thead>
                      <tr>
                        <th>Agent</th>
                        <th>Reported Signal / Condition</th>
                        <th>Cross-Check Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[
                        ["fundamental", "Fundamental Analysis"],
                        ["technical", "Technical Analysis"],
                        ["news", "News & Sentiment"],
                        ["risk", "Risk Assessment"],
                      ].map(([key, label]) => (
                        <tr key={key}>
                          <td><strong>{label}</strong></td>
                          <td>
                            <span className={`reports-pill ${signalTone(conf.signal_matrix?.[key])}`}>
                              {conf.signal_matrix?.[key] || "N/A"}
                            </span>
                          </td>
                          <td>
                            {conf.checked_agents?.includes(key)
                              ? "Included"
                              : "Unavailable / Skipped"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {conf.cross_agent_conflicts?.length > 0 && (
                  <div className="reports-subblock">
                    <h4>Cross-Agent Signal Conflicts</h4>
                    <ul>{conf.cross_agent_conflicts.map((item, i) => <li key={i}>{item}</li>)}</ul>
                  </div>
                )}
                {conf.news_conflicts?.length > 0 && (
                  <div className="reports-subblock">
                    <h4>Conflicting / Unconfirmed News Reports</h4>
                    <ul>{conf.news_conflicts.map((item, i) => <li key={i}>{item}</li>)}</ul>
                  </div>
                )}
              </section>

              {/* Section G: Sources, Timestamps & Limitations */}
              <section className="reports-card reports-section">
                <h3 className="reports-section-heading">G. Sources, Timestamps, and Limitations</h3>
                <div className="reports-kv-grid">
                  <div><span>Report Generated</span><strong>{fmtTimestamp(srcSec.report_generated_at)}</strong></div>
                  <div><span>Data Retrieved</span><strong>{fmtTimestamp(srcSec.data_retrieved_at)}</strong></div>
                  <div><span>Analysis Period</span><strong>{srcSec.analysis_period}</strong></div>
                  <div><span>Financial Period</span><strong>{srcSec.financial_reporting_period || "Unavailable"}</strong></div>
                  <div><span>Price Data Range</span><strong>{srcSec.price_date_range || "Unavailable"}</strong></div>
                  <div><span>Total Cited Sources</span><strong>{srcSec.sources?.length || 0}</strong></div>
                </div>

                {srcSec.sources?.length > 0 && (
                  <div className="reports-subblock">
                    <h4>Source References</h4>
                    <div className="reports-table-wrap">
                      <table className="reports-table">
                        <thead>
                          <tr>
                            <th>Source</th>
                            <th>Type</th>
                            <th>Title / Reference</th>
                            <th>Published</th>
                          </tr>
                        </thead>
                        <tbody>
                          {srcSec.sources.map((s, idx) => {
                            const href = safeHttpUrl(s.url);
                            return (
                              <tr key={idx}>
                                <td><strong>{s.source_name}</strong></td>
                                <td className="nowrap">{formatLabel(s.source_type)}</td>
                                <td>
                                  {href ? (
                                    <a href={href} target="_blank" rel="noreferrer" className="reports-ext-link">
                                      {s.title || s.url} <ExternalLink size={12} />
                                    </a>
                                  ) : (
                                    s.title || s.source_name
                                  )}
                                </td>
                                <td className="nowrap">{s.published_at ? s.published_at.slice(0, 10) : "—"}</td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {srcSec.missing_sections?.length > 0 && (
                  <div className="reports-subblock">
                    <h4>Missing or Incomplete Information</h4>
                    <ul>{srcSec.missing_sections.map((item, i) => <li key={i}>{item}</li>)}</ul>
                  </div>
                )}
                {srcSec.data_limitations?.length > 0 && (
                  <div className="reports-subblock">
                    <h4>Data Limitations</h4>
                    <ul>{srcSec.data_limitations.map((item, i) => <li key={i}>{item}</li>)}</ul>
                  </div>
                )}
                {srcSec.warnings?.length > 0 && (
                  <div className="reports-subblock">
                    <h4>Warnings</h4>
                    <ul>{srcSec.warnings.map((item, i) => <li key={i}>{item}</li>)}</ul>
                  </div>
                )}
                {srcSec.uncertainty_notes?.length > 0 && (
                  <div className="reports-subblock">
                    <h4>Uncertainty Notes</h4>
                    <ul>{srcSec.uncertainty_notes.map((item, i) => <li key={i}>{item}</li>)}</ul>
                  </div>
                )}

                <div className="reports-disclaimer">
                  <strong>Disclaimer:</strong> {srcSec.disclaimer}
                </div>
              </section>
            </article>
          )}
        </main>
      </div>
    </div>
  );
}

export default ResearchReports;
