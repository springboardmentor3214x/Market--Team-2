"""
Module 8 — Research Report Exporters (PDF via ReportLab + Charts, and Markdown).

Generates:
  1. Properly formatted institutional-style PDF reports with embedded
     high-DPI Matplotlib price/indicator charts rendered in-memory via the
     thread-safe Object-Oriented Figure/FigureCanvasAgg API (no global pyplot
     state and no temporary disk files).
  2. Clean GitHub-flavored Markdown (.md) reports with headings, tables,
     clickable source links, publication dates, timestamps, and limitations.

All dynamic strings are XML-escaped for ReportLab Paragraphs and pipe-escaped
for Markdown tables; only validated http/https URLs become clickable links.
"""

from __future__ import annotations

import io
import logging
import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
from xml.sax.saxutils import escape as xml_escape

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from backend.app.schemas.report import (
    NewsSection,
    ResearchReportDocument,
    TechnicalSection,
)

logger = logging.getLogger(__name__)

# Brand palette matching frontend tokens (Navy + Teal + Slate)
NAVY = colors.HexColor("#101c35")
TEAL = colors.HexColor("#0d9488")
TEAL_LIGHT = colors.HexColor("#f0fdfa")
BLUE = colors.HexColor("#5276e8")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748b")
BORDER = colors.HexColor("#dbe2ea")
SURFACE = colors.HexColor("#f8fafc")
AMBER_BG = colors.HexColor("#fef3c7")
AMBER_BORDER = colors.HexColor("#d97706")
AMBER_TEXT = colors.HexColor("#92400e")
GREEN_BG = colors.HexColor("#dcfce7")
GREEN_TEXT = colors.HexColor("#166534")
RED_BG = colors.HexColor("#ffe4e6")
RED_TEXT = colors.HexColor("#be123c")
GRAY_BG = colors.HexColor("#e2e8f0")

CONTENT_WIDTH = A4[0] - 1.1 * inch


# ── Formatting & Escaping Helpers ─────────────────────────────────────────────

def _safe_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
        return None if (math.isnan(num) or math.isinf(num)) else num
    except (TypeError, ValueError):
        return None


def _safe_url(url: Optional[str]) -> Optional[str]:
    text = str(url or "").strip()
    if not text:
        return None
    try:
        parsed = urlparse(text)
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            return text
    except Exception:
        pass
    return None


def _pdf_text(text: Any) -> str:
    """Safely escape arbitrary text for ReportLab Paragraph XML markup."""
    if text is None:
        return "N/A"
    cleaned = str(text).replace("\r\n", "\n").replace("\r", "\n").strip()
    if not cleaned:
        return "N/A"
    return xml_escape(cleaned).replace("\n", "<br/>")


def _pdf_link(label: str, url: Optional[str]) -> str:
    safe_u = _safe_url(url)
    escaped_label = _pdf_text(label)
    if not safe_u:
        return escaped_label
    escaped_href = xml_escape(safe_u, {'"': "&quot;"})
    return f'<a href="{escaped_href}" color="#0d9488"><u>{escaped_label}</u></a>'


def _md_cell(text: Any) -> str:
    if text is None:
        return "N/A"
    cleaned = str(text).replace("\r\n", " ").replace("\n", " ").strip()
    if not cleaned:
        return "N/A"
    return cleaned.replace("|", "\\|")


def _md_link(label: str, url: Optional[str]) -> str:
    safe_u = _safe_url(url)
    safe_label = _md_cell(label).replace("[", "\\[").replace("]", "\\]")
    if not safe_u:
        return safe_label
    return f"[{safe_label}]({safe_u})"


def _fmt_num(val: Optional[float], decimals: int = 2, suffix: str = "") -> str:
    if val is None:
        return "N/A"
    return f"{val:,.{decimals}f}{suffix}"


def _fmt_money(val: Optional[float], currency: Optional[str] = None) -> str:
    if val is None:
        return "N/A"
    abs_val = abs(val)
    if abs_val >= 1e12:
        scaled = f"{val / 1e12:,.2f}T"
    elif abs_val >= 1e9:
        scaled = f"{val / 1e9:,.2f}B"
    elif abs_val >= 1e6:
        scaled = f"{val / 1e6:,.2f}M"
    else:
        scaled = f"{val:,.2f}"
    return f"{currency} {scaled}" if currency else scaled


def _fmt_timestamp(ts: Optional[str]) -> str:
    if not ts:
        return "Unavailable"
    try:
        normalized = ts.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return ts


def build_download_filename(doc: ResearchReportDocument, fmt: str) -> str:
    """Produces a safe attachment filename (no path traversal or header injection)."""
    raw_ticker = re.sub(r"[^A-Za-z0-9._-]", "_", doc.company_overview.ticker or "STOCK")
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    ext = "pdf" if fmt == "pdf" else "md"
    return f"{raw_ticker}_research_report_{date_part}.{ext}"


# ── Thread-Safe Matplotlib Technical Chart Renderer ──────────────────────────

def _pick_series_key(series: List[Dict[str, Any]], preferred: List[str]) -> Optional[str]:
    for key in preferred:
        if any(_safe_float(row.get(key)) is not None for row in series):
            return key
    for row in series:
        for k in row.keys():
            for pref in preferred:
                prefix = pref.split("_")[0] + "_"
                if k.startswith(prefix) and _safe_float(row.get(k)) is not None:
                    return k
    return None


def _fig_to_png_buffer(fig: Figure) -> io.BytesIO:
    buf = io.BytesIO()
    canvas = FigureCanvasAgg(fig)
    canvas.print_png(buf)
    buf.seek(0)
    return buf


def _format_date_ticks(dates: List[str], max_ticks: int = 6) -> Tuple[List[int], List[str]]:
    n = len(dates)
    if n <= max_ticks:
        return list(range(n)), dates
    step = max(1, (n - 1) // (max_ticks - 1))
    positions = list(range(0, n, step))
    if positions[-1] != n - 1:
        positions.append(n - 1)
    return positions, [dates[i] for i in positions]


def render_technical_chart_buffers(
    tech: TechnicalSection,
    ticker: str,
    currency: Optional[str] = None,
) -> Dict[str, io.BytesIO]:
    """
    Renders up to 3 Matplotlib PNG charts into in-memory BytesIO buffers:
      - price_ma: Close price with SMA(20), SMA(50), and EMA(12)
      - rsi: RSI(14) with 70/30 overbought/oversold reference lines
      - macd: MACD line, Signal line, and Histogram bars
    """
    series = [
        row for row in (tech.series or [])
        if isinstance(row, dict) and _safe_float(row.get("close")) is not None
    ]
    if len(series) < 2:
        return {}

    dates = [str(row.get("date") or "")[:10] for row in series]
    x = list(range(len(series)))
    tick_pos, tick_labels = _format_date_ticks(dates, max_ticks=6)
    closes = [_safe_float(row.get("close")) for row in series]

    buffers: Dict[str, io.BytesIO] = {}

    def _vals(key: Optional[str]) -> List[Optional[float]]:
        if not key:
            return []
        return [_safe_float(row.get(key)) for row in series]

    def _to_nan(values: List[Optional[float]]) -> List[float]:
        return [v if v is not None else float("nan") for v in values]

    # Chart 1: Price & Moving Averages
    try:
        fig = Figure(figsize=(7.2, 2.75), dpi=150)
        fig.patch.set_facecolor("white")
        ax = fig.add_subplot(111)
        ax.set_facecolor("#fafbfd")

        ax.plot(x, _to_nan(closes), label="Close Price", color="#101c35", linewidth=1.7)
        sma20_key = _pick_series_key(series, ["SMA_20", "SMA_10"])
        sma50_key = _pick_series_key(series, ["SMA_50"])
        ema12_key = _pick_series_key(series, ["EMA_12"])

        if sma20_key:
            ax.plot(x, _to_nan(_vals(sma20_key)), label=sma20_key.replace("_", "(") + ")", color="#0d9488", linewidth=1.2)
        if ema12_key:
            ax.plot(x, _to_nan(_vals(ema12_key)), label=ema12_key.replace("_", "(") + ")", color="#5276e8", linewidth=1.1, linestyle="--")
        if sma50_key:
            ax.plot(x, _to_nan(_vals(sma50_key)), label=sma50_key.replace("_", "(") + ")", color="#d97706", linewidth=1.2, linestyle="-.")

        price_unit = f" ({currency})" if currency else ""
        ax.set_title(f"{ticker} — Historical Close Price & Moving Averages{price_unit}", fontsize=9.5, fontweight="bold", color="#101c35", pad=8)
        ax.set_ylabel(f"Price{price_unit}", fontsize=8, color="#334155")
        ax.set_xticks(tick_pos)
        ax.set_xticklabels(tick_labels, fontsize=7, color="#475569")
        ax.tick_params(axis="y", labelsize=7.5, colors="#475569")
        ax.grid(True, linestyle=":", linewidth=0.6, color="#cbd5e1")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color("#cbd5e1")
        ax.spines["bottom"].set_color("#cbd5e1")
        ax.legend(loc="upper left", fontsize=7, frameon=True, facecolor="white", edgecolor="#e2e8f0", ncol=4)
        fig.tight_layout(pad=1.0)
        buffers["price_ma"] = _fig_to_png_buffer(fig)
    except Exception as exc:
        logger.warning("Failed to render price/MA chart for %s: %s", ticker, exc)

    # Chart 2: RSI
    rsi_key = _pick_series_key(series, ["RSI_14"])
    if rsi_key:
        rsi_vals = _vals(rsi_key)
        if sum(1 for v in rsi_vals if v is not None) >= 2:
            try:
                fig = Figure(figsize=(7.2, 1.9), dpi=150)
                fig.patch.set_facecolor("white")
                ax = fig.add_subplot(111)
                ax.set_facecolor("#fafbfd")
                ax.axhspan(30, 70, color="#e2e8f0", alpha=0.35, label="Neutral Zone (30–70)")
                ax.axhline(70, color="#dc2626", linestyle="--", linewidth=0.9, label="Overbought (70)")
                ax.axhline(30, color="#16a34a", linestyle="--", linewidth=0.9, label="Oversold (30)")
                ax.plot(x, _to_nan(rsi_vals), color="#5276e8", linewidth=1.4, label=rsi_key.replace("_", "(") + ")")
                ax.set_ylim(0, 100)
                ax.set_title(f"{ticker} — Relative Strength Index ({rsi_key.replace('_', ' ')})", fontsize=9, fontweight="bold", color="#101c35", pad=6)
                ax.set_ylabel("RSI", fontsize=8, color="#334155")
                ax.set_xticks(tick_pos)
                ax.set_xticklabels(tick_labels, fontsize=7, color="#475569")
                ax.tick_params(axis="y", labelsize=7.5, colors="#475569")
                ax.grid(True, linestyle=":", linewidth=0.5, color="#cbd5e1")
                ax.spines["top"].set_visible(False)
                ax.spines["right"].set_visible(False)
                ax.spines["left"].set_color("#cbd5e1")
                ax.spines["bottom"].set_color("#cbd5e1")
                ax.legend(loc="upper left", fontsize=6.5, frameon=True, facecolor="white", edgecolor="#e2e8f0", ncol=4)
                fig.tight_layout(pad=0.9)
                buffers["rsi"] = _fig_to_png_buffer(fig)
            except Exception as exc:
                logger.warning("Failed to render RSI chart for %s: %s", ticker, exc)

    # Chart 3: MACD
    macd_vals = _vals("MACD")
    sig_vals = _vals("MACD_Signal")
    hist_vals = _vals("MACD_Histogram")
    if sum(1 for v in macd_vals if v is not None) >= 2:
        try:
            fig = Figure(figsize=(7.2, 2.0), dpi=150)
            fig.patch.set_facecolor("white")
            ax = fig.add_subplot(111)
            ax.set_facecolor("#fafbfd")
            ax.axhline(0, color="#94a3b8", linewidth=0.8)
            if hist_vals:
                bar_x = [i for i, v in enumerate(hist_vals) if v is not None]
                bar_y = [float(v) for v in hist_vals if v is not None]
                bar_colors = ["#16a34a" if v >= 0 else "#dc2626" for v in bar_y]
                ax.bar(bar_x, bar_y, color=bar_colors, alpha=0.45, width=0.7, label="Histogram")
            ax.plot(x, _to_nan(macd_vals), color="#101c35", linewidth=1.3, label="MACD (12,26)")
            if sig_vals:
                ax.plot(x, _to_nan(sig_vals), color="#d97706", linewidth=1.2, linestyle="--", label="Signal (9)")
            ax.set_title(f"{ticker} — MACD (12, 26, 9)", fontsize=9, fontweight="bold", color="#101c35", pad=6)
            ax.set_ylabel("Value", fontsize=8, color="#334155")
            ax.set_xticks(tick_pos)
            ax.set_xticklabels(tick_labels, fontsize=7, color="#475569")
            ax.tick_params(axis="y", labelsize=7.5, colors="#475569")
            ax.grid(True, linestyle=":", linewidth=0.5, color="#cbd5e1")
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color("#cbd5e1")
            ax.spines["bottom"].set_color("#cbd5e1")
            ax.legend(loc="upper left", fontsize=6.5, frameon=True, facecolor="white", edgecolor="#e2e8f0", ncol=3)
            fig.tight_layout(pad=0.9)
            buffers["macd"] = _fig_to_png_buffer(fig)
        except Exception as exc:
            logger.warning("Failed to render MACD chart for %s: %s", ticker, exc)

    # Chart 4: Trading Volume
    vol_vals = _vals("volume")
    if sum(1 for v in vol_vals if v is not None and v > 0) >= 2:
        try:
            fig = Figure(figsize=(7.2, 1.75), dpi=150)
            fig.patch.set_facecolor("white")
            ax = fig.add_subplot(111)
            ax.set_facecolor("#fafbfd")
            bar_x = [i for i, v in enumerate(vol_vals) if v is not None]
            bar_y = [float(v) for v in vol_vals if v is not None]
            ax.bar(bar_x, bar_y, color="#0d9488", alpha=0.65, width=0.72, label="Volume")
            ax.set_title(f"{ticker} — Historical Trading Volume", fontsize=9, fontweight="bold", color="#101c35", pad=6)
            ax.set_ylabel("Shares", fontsize=8, color="#334155")
            ax.ticklabel_format(style="plain", axis="y")
            ax.set_xticks(tick_pos)
            ax.set_xticklabels(tick_labels, fontsize=7, color="#475569")
            ax.tick_params(axis="y", labelsize=7, colors="#475569")
            ax.grid(True, linestyle=":", linewidth=0.5, color="#cbd5e1", axis="y")
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color("#cbd5e1")
            ax.spines["bottom"].set_color("#cbd5e1")
            fig.tight_layout(pad=0.9)
            buffers["volume"] = _fig_to_png_buffer(fig)
        except Exception as exc:
            logger.warning("Failed to render Volume chart for %s: %s", ticker, exc)

    return buffers


# ── ReportLab Numbered Canvas (Page X of Y) ───────────────────────────────────

class _NumberedReportCanvas(pdf_canvas.Canvas):
    def __init__(self, *args, ticker_label: str = "", generated_label: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: List[Dict[str, Any]] = []
        self._ticker_label = ticker_label
        self._generated_label = generated_label

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(total_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, total_pages: int):
        width, height = A4
        page_num = self._pageNumber
        self.saveState()

        # Subtle running header on pages 2+
        if page_num > 1:
            self.setStrokeColor(BORDER)
            self.setLineWidth(0.5)
            self.line(0.55 * inch, height - 0.48 * inch, width - 0.55 * inch, height - 0.48 * inch)
            self.setFont("Helvetica-Bold", 7.5)
            self.setFillColor(NAVY)
            self.drawString(0.55 * inch, height - 0.40 * inch, f"Market Research AI  ·  {self._ticker_label}")
            self.setFont("Helvetica", 7.5)
            self.setFillColor(MUTED)
            self.drawRightString(width - 0.55 * inch, height - 0.40 * inch, "AI-Powered Stock Research Report")

        # Footer on every page
        self.setStrokeColor(BORDER)
        self.setLineWidth(0.5)
        self.line(0.55 * inch, 0.48 * inch, width - 0.55 * inch, 0.48 * inch)
        self.setFont("Helvetica", 7.2)
        self.setFillColor(MUTED)
        self.drawString(0.55 * inch, 0.32 * inch, f"Generated {self._generated_label}  ·  Informational research only — not investment advice")
        self.drawRightString(width - 0.55 * inch, 0.32 * inch, f"Page {page_num} of {total_pages}")
        self.restoreState()


def _signal_colors(signal: Optional[str]) -> Tuple[colors.Color, colors.Color]:
    text = str(signal or "").upper()
    if any(w in text for w in ("STRONG", "BULLISH", "POSITIVE", "LOW")):
        return GREEN_BG, GREEN_TEXT
    if any(w in text for w in ("WEAK", "BEARISH", "NEGATIVE", "HIGH", "VERY HIGH", "VERY_HIGH")):
        return RED_BG, RED_TEXT
    if any(w in text for w in ("MIXED", "MODERATE", "PARTIAL")):
        return AMBER_BG, AMBER_TEXT
    return GRAY_BG, SLATE


def _make_pdf_styles() -> Dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "banner_eyebrow": ParagraphStyle(
            "banner_eyebrow", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=8, textColor=colors.HexColor("#5eead4"), spaceAfter=4,
        ),
        "banner_title": ParagraphStyle(
            "banner_title", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=19, leading=23, textColor=colors.white, alignment=TA_LEFT, spaceAfter=4,
        ),
        "banner_sub": ParagraphStyle(
            "banner_sub", parent=base["Normal"], fontName="Helvetica",
            fontSize=9, leading=13, textColor=colors.HexColor("#cbd5e1"),
        ),
        "section_h": ParagraphStyle(
            "section_h", parent=base["Heading2"], fontName="Helvetica-Bold",
            fontSize=12.5, leading=16, textColor=NAVY, spaceBefore=14, spaceAfter=6,
            keepWithNext=True,
        ),
        "sub_h": ParagraphStyle(
            "sub_h", parent=base["Heading3"], fontName="Helvetica-Bold",
            fontSize=9.5, leading=12.5, textColor=TEAL, spaceBefore=8, spaceAfter=4,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "body", parent=base["Normal"], fontName="Helvetica",
            fontSize=8.7, leading=12.5, textColor=SLATE, spaceAfter=5,
        ),
        "small": ParagraphStyle(
            "small", parent=base["Normal"], fontName="Helvetica",
            fontSize=7.7, leading=10.5, textColor=MUTED, spaceAfter=3,
        ),
        "bullet": ParagraphStyle(
            "bullet", parent=base["Normal"], fontName="Helvetica",
            fontSize=8.4, leading=12, textColor=SLATE, leftIndent=12, spaceAfter=2.5,
        ),
        "cell": ParagraphStyle(
            "cell", parent=base["Normal"], fontName="Helvetica",
            fontSize=7.8, leading=10.2, textColor=SLATE,
        ),
        "cell_bold": ParagraphStyle(
            "cell_bold", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=7.8, leading=10.2, textColor=NAVY,
        ),
        "cell_header": ParagraphStyle(
            "cell_header", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=7.8, leading=10.2, textColor=colors.white,
        ),
        "score_label": ParagraphStyle(
            "score_label", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=7.0, textColor=MUTED, alignment=TA_CENTER, spaceAfter=2,
        ),
        "score_val": ParagraphStyle(
            "score_val", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=9.0, alignment=TA_CENTER,
        ),
        "callout": ParagraphStyle(
            "callout", parent=base["Normal"], fontName="Helvetica",
            fontSize=8.4, leading=12, textColor=SLATE,
        ),
        "caveat": ParagraphStyle(
            "caveat", parent=base["Normal"], fontName="Helvetica-Oblique",
            fontSize=7.9, leading=11, textColor=MUTED, spaceBefore=3, spaceAfter=4,
        ),
    }


def _kv_table(rows: List[Tuple[str, str]], styles: Dict[str, ParagraphStyle]) -> Table:
    """Renders a crisp 2-pair (4-column) key-value metadata/KPI table."""
    data = []
    for i in range(0, len(rows), 2):
        left_k, left_v = rows[i]
        if i + 1 < len(rows):
            right_k, right_v = rows[i + 1]
        else:
            right_k, right_v = "", ""
        data.append([
            Paragraph(_pdf_text(left_k), styles["cell_bold"]),
            Paragraph(_pdf_text(left_v), styles["cell"]),
            Paragraph(_pdf_text(right_k) if right_k else "", styles["cell_bold"]),
            Paragraph(_pdf_text(right_v) if right_k else "", styles["cell"]),
        ])
    col_w = [CONTENT_WIDTH * 0.22, CONTENT_WIDTH * 0.28, CONTENT_WIDTH * 0.22, CONTENT_WIDTH * 0.28]
    tbl = Table(data, colWidths=col_w, repeatRows=0)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), SURFACE),
        ("BACKGROUND", (2, 0), (2, -1), SURFACE),
        ("GRID", (0, 0), (-1, -1), 0.45, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return tbl


def _callout_box(
    title: str,
    body_html: str,
    bg: colors.Color,
    border_color: colors.Color,
    styles: Dict[str, ParagraphStyle],
) -> Table:
    content = [[Paragraph(f"<b>{_pdf_text(title)}</b><br/>{body_html}", styles["callout"])]]
    tbl = Table(content, colWidths=[CONTENT_WIDTH])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.8, border_color),
        ("LINEBEFORE", (0, 0), (0, -1), 3.0, border_color),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
    ]))
    return tbl


def _section_divider(title: str, styles: Dict[str, ParagraphStyle]) -> Table:
    tbl = Table([[Paragraph(_pdf_text(title), ParagraphStyle(
        "sec_div", fontName="Helvetica-Bold", fontSize=11, textColor=NAVY,
    ))]], colWidths=[CONTENT_WIDTH])
    tbl.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, 0), 1.4, TEAL),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    return tbl


def _bullet_list(items: List[str], styles: Dict[str, ParagraphStyle]) -> List[Paragraph]:
    return [Paragraph(f"&bull;&nbsp;{_pdf_text(item)}", styles["bullet"]) for item in items]


def export_report_to_pdf(doc: ResearchReportDocument) -> bytes:
    """Renders a complete Module 8 ResearchReportDocument to PDF bytes via ReportLab."""
    buf = io.BytesIO()
    ov = doc.company_overview
    fund = doc.fundamental_analysis
    tech = doc.technical_analysis
    news = doc.news_and_sentiment
    risk = doc.risk_assessment
    conf = doc.conflicting_findings
    src_sec = doc.sources_and_limitations

    generated_label = _fmt_timestamp(src_sec.report_generated_at)
    styles = _make_pdf_styles()

    pdf = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.62 * inch,
        bottomMargin=0.62 * inch,
        title=f"{ov.company_name} ({ov.ticker}) Research Report",
        author="Market Research AI",
        subject=f"Multi-Agent Equity Research Report ({ov.analysis_period})",
    )

    story: List[Any] = []

    # ── Header Banner ─────────────────────────────────────────────────────────
    banner_html = (
        f"Exchange/Market: {_pdf_text(ov.exchange or ov.market)}"
        f"&nbsp;&nbsp;|&nbsp;&nbsp;Period: {_pdf_text(ov.analysis_period)}"
        f"&nbsp;&nbsp;|&nbsp;&nbsp;Status: {_pdf_text(doc.workflow_status.upper())}"
        f"&nbsp;&nbsp;|&nbsp;&nbsp;Completeness: {_pdf_text(doc.report_completeness.replace('_', ' ').title())}<br/>"
        f"Report Date: {_pdf_text(generated_label)}"
        f"&nbsp;&nbsp;|&nbsp;&nbsp;Narrative Engine: {_pdf_text(doc.narrative_engine)}"
    )
    banner_tbl = Table(
        [[
            Paragraph("MARKET RESEARCH AI  ·  MODULE 8 MULTI-AGENT EQUITY RESEARCH REPORT", styles["banner_eyebrow"]),
        ], [
            Paragraph(f"{_pdf_text(ov.company_name)} ({_pdf_text(ov.ticker)})", styles["banner_title"]),
        ], [
            Paragraph(banner_html, styles["banner_sub"]),
        ]],
        colWidths=[CONTENT_WIDTH],
    )
    banner_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LINEBELOW", (0, -1), (-1, -1), 3.0, TEAL),
        ("TOPPADDING", (0, 0), (-1, 0), 14),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 13),
        ("TOPPADDING", (0, 1), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -2), 1),
        ("LEFTPADDING", (0, 0), (-1, -1), 16),
        ("RIGHTPADDING", (0, 0), (-1, -1), 16),
    ]))
    story.append(banner_tbl)
    story.append(Spacer(1, 10))

    # ── 4-Agent Signal Scorecard ──────────────────────────────────────────────
    score_items = [
        ("FUNDAMENTAL", conf.signal_matrix.get("fundamental") or "N/A"),
        ("TECHNICAL", conf.signal_matrix.get("technical") or "N/A"),
        ("NEWS SENTIMENT", conf.signal_matrix.get("news") or "N/A"),
        ("RISK LEVEL", conf.signal_matrix.get("risk") or "N/A"),
    ]
    score_row = []
    score_style_cmds = [
        ("GRID", (0, 0), (-1, -1), 0.6, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]
    for idx, (lbl, val) in enumerate(score_items):
        bg_c, txt_c = _signal_colors(val)
        score_style_cmds.append(("BACKGROUND", (idx, 0), (idx, 0), bg_c))
        val_style = ParagraphStyle(
            f"sv_{idx}", parent=styles["score_val"], textColor=txt_c,
        )
        score_row.append(
            Table(
                [[Paragraph(lbl, styles["score_label"])], [Paragraph(_pdf_text(val), val_style)]],
                colWidths=[(CONTENT_WIDTH / 4.0) - 8],
                style=TableStyle([
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ]),
            )
        )
    score_tbl = Table([score_row], colWidths=[CONTENT_WIDTH / 4.0] * 4)
    score_tbl.setStyle(TableStyle(score_style_cmds))
    story.append(score_tbl)
    story.append(Spacer(1, 9))

    # Executive Summary
    story.append(_callout_box("Executive Summary", _pdf_text(doc.executive_summary), TEAL_LIGHT, TEAL, styles))
    story.append(Spacer(1, 4))

    # ── Section A: Company Overview ───────────────────────────────────────────
    story.append(_section_divider("A. Company Overview", styles))
    story.append(Spacer(1, 5))
    price_range_str = (
        f"{ov.price_date_start} to {ov.price_date_end} ({ov.trading_days_count} trading days)"
        if ov.price_date_start and ov.price_date_end
        else "Unavailable"
    )
    overview_rows = [
        ("Company Name", ov.company_name),
        ("Ticker Symbol", ov.yf_symbol or ov.ticker),
        ("Exchange / Market", ov.exchange or ov.market),
        ("Currency", ov.currency or "N/A"),
        ("Sector", ov.sector or "Unavailable"),
        ("Industry", ov.industry or "Unavailable"),
        ("Market Cap", _fmt_money(ov.market_cap, ov.currency)),
        ("Analysis Period", ov.analysis_period),
        ("Report Generated", generated_label),
        ("Price Data Range", price_range_str),
    ]
    story.append(_kv_table(overview_rows, styles))
    story.append(Spacer(1, 5))
    if ov.description:
        story.append(Paragraph(f"<b>Business Description:</b> {_pdf_text(ov.description)}", styles["body"]))
    else:
        story.append(Paragraph("<i>Company business description is unavailable from the retrieved profile source.</i>", styles["caveat"]))
    if ov.website and _safe_url(ov.website):
        story.append(Paragraph(f"<b>Official Website:</b> {_pdf_link(ov.website, ov.website)}", styles["small"]))

    # ── Section B: Fundamental Analysis ───────────────────────────────────────
    story.append(_section_divider("B. Fundamental Analysis", styles))
    story.append(Spacer(1, 5))
    if not fund.available:
        story.append(_callout_box(
            f"Fundamental Analysis Unavailable ({fund.status.upper()})",
            _pdf_text(fund.narrative or "No financial figures were assumed or generated."),
            GRAY_BG, MUTED, styles,
        ))
    else:
        story.append(Paragraph(_pdf_text(fund.narrative), styles["body"]))
        fund_rows = [
            ("Fundamental Signal", fund.signal or "N/A"),
            ("Reporting Period", fund.reporting_period or "N/A"),
            ("Revenue", _fmt_money(fund.revenue, fund.currency)),
            ("Net Income", _fmt_money(fund.net_income, fund.currency)),
            ("Revenue Growth (YoY)", _fmt_num(fund.revenue_growth_pct, 2, "%")),
            ("Earnings Growth (YoY)", _fmt_num(fund.earnings_growth_pct, 2, "%")),
            ("Net Profit Margin", _fmt_num(fund.net_margin_pct, 2, "%")),
            ("Return on Equity (ROE)", _fmt_num(fund.roe, 2, "%")),
            ("P/E Ratio", _fmt_num(fund.pe_ratio)),
            ("P/B Ratio", _fmt_num(fund.pb_ratio)),
            ("Total Assets", _fmt_money(fund.total_assets, fund.currency)),
            ("Total Debt", _fmt_money(fund.total_debt, fund.currency)),
            ("Shareholders' Equity", _fmt_money(fund.shareholders_equity, fund.currency)),
            ("Debt / Assets", _fmt_num(fund.debt_to_assets, 4)),
            ("Debt / Equity", _fmt_num(fund.debt_to_equity, 4)),
            ("Asset Turnover", _fmt_num(fund.asset_turnover, 4)),
        ]
        story.append(_kv_table(fund_rows, styles))
        if fund.historical_comparison:
            story.append(Spacer(1, 4))
            story.append(Paragraph(f"<b>Historical Performance:</b> {_pdf_text(fund.historical_comparison)}", styles["body"]))
        if fund.peer_comparison:
            story.append(Paragraph(f"<b>Peer Comparison:</b> {_pdf_text(fund.peer_comparison)}", styles["body"]))
        if fund.threshold_basis:
            story.append(Paragraph(f"Methodology: {_pdf_text(fund.threshold_basis)}", styles["caveat"]))

    # ── Section C: Technical Analysis ─────────────────────────────────────────
    story.append(_section_divider("C. Technical Analysis", styles))
    story.append(Spacer(1, 5))
    if not tech.available:
        story.append(_callout_box(
            f"Technical Analysis Unavailable ({tech.status.upper()})",
            _pdf_text(tech.narrative or "No historical indicators were generated."),
            GRAY_BG, MUTED, styles,
        ))
    else:
        story.append(Paragraph(_pdf_text(tech.narrative), styles["body"]))
        ts = tech.trend_summary
        tech_rows = [
            ("Technical Condition", (tech.signal or "N/A").upper()),
            ("Historical Volatility", _fmt_num(tech.historical_volatility, 2, "%")),
            ("SMA (Primary / 20)", _fmt_num(tech.sma)),
            ("SMA (5 / 50)", f"{_fmt_num(tech.sma_5)} / {_fmt_num(tech.sma_50)}"),
            ("EMA (12)", _fmt_num(tech.ema)),
            ("RSI (14)", f"{_fmt_num(tech.rsi)} ({ts.rsi_zone})" if (ts and ts.rsi_zone and tech.rsi is not None) else _fmt_num(tech.rsi)),
            ("MACD (12, 26)", _fmt_num(tech.macd, 4)),
            ("MACD Signal / Hist.", f"{_fmt_num(tech.macd_signal, 4)} / {_fmt_num(tech.macd_histogram, 4)}"),
        ]
        if ts and ts.start_close is not None:
            tech_rows.extend([
                ("Period Change", f"{_fmt_num(ts.period_change_abs)} ({_fmt_num(ts.period_change_pct, 2, '%')})"),
                ("Period High / Low", f"{_fmt_num(ts.period_high)} / {_fmt_num(ts.period_low)}"),
            ])
        story.append(_kv_table(tech_rows, styles))

        # Embedded Matplotlib Charts
        chart_bufs = render_technical_chart_buffers(tech, ov.ticker, ov.currency)
        if chart_bufs:
            story.append(Spacer(1, 6))
            story.append(Paragraph("Price &amp; Indicator Charts", styles["sub_h"]))
            for key, aspect in (("price_ma", 2.75 / 7.2), ("rsi", 1.9 / 7.2), ("macd", 2.0 / 7.2), ("volume", 1.75 / 7.2)):
                if key in chart_bufs:
                    img_w = CONTENT_WIDTH
                    img_h = img_w * aspect
                    story.append(Image(chart_bufs[key], width=img_w, height=img_h))
                    story.append(Spacer(1, 4))
        else:
            story.append(Paragraph("<i>Historical price series unavailable for embedding indicator charts.</i>", styles["caveat"]))

        story.append(Paragraph(f"Note: {_pdf_text(tech.caveat)}", styles["caveat"]))

    # ── Section D: News & Sentiment Summary ───────────────────────────────────
    story.append(_section_divider("D. News and Sentiment Summary", styles))
    story.append(Spacer(1, 5))
    if not news.available:
        story.append(_callout_box(
            f"News & Sentiment Unavailable ({news.status.upper()})",
            _pdf_text(news.narrative or "No news articles or announcements were fabricated."),
            GRAY_BG, MUTED, styles,
        ))
    else:
        story.append(Paragraph(_pdf_text(news.narrative), styles["body"]))
        news_rows = [
            ("Overall Sentiment", (news.overall_sentiment or "N/A").replace("_", " ").upper()),
            ("Sentiment Score", f"{news.sentiment_score:+.2f}" if news.sentiment_score is not None else "N/A"),
            ("Total Items", str(news.total_articles)),
            ("Pos / Neg / Neu", f"{news.positive_count} / {news.negative_count} / {news.neutral_count}"),
            ("Official Announcements", str(news.official_announcements_count)),
            ("Third-Party Reports", str(news.news_reports_count)),
        ]
        story.append(_kv_table(news_rows, styles))

        if news.corporate_events:
            story.append(Paragraph("Key Corporate Events &amp; Announcements", styles["sub_h"]))
            ev_data = [[
                Paragraph("Date", styles["cell_header"]),
                Paragraph("Category", styles["cell_header"]),
                Paragraph("Event &amp; Relevance", styles["cell_header"]),
                Paragraph("Sentiment", styles["cell_header"]),
            ]]
            for ev in news.corporate_events[:10]:
                rel = f"<br/><i>{_pdf_text(ev.relevance_explanation)}</i>" if ev.relevance_explanation else ""
                ev_data.append([
                    Paragraph(_pdf_text(ev.published_at[:10]), styles["cell"]),
                    Paragraph(_pdf_text(ev.event_type), styles["cell_bold"]),
                    Paragraph(f"{_pdf_link(ev.headline, ev.url)} ({_pdf_text(ev.source)}){rel}", styles["cell"]),
                    Paragraph(_pdf_text(ev.sentiment.upper()), styles["cell_bold"]),
                ])
            ev_tbl = Table(ev_data, colWidths=[CONTENT_WIDTH * 0.12, CONTENT_WIDTH * 0.20, CONTENT_WIDTH * 0.56, CONTENT_WIDTH * 0.12], repeatRows=1)
            ev_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SURFACE]),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(ev_tbl)

        if news.articles:
            story.append(Paragraph("Retrieved News Sources", styles["sub_h"]))
            art_data = [[
                Paragraph("Date", styles["cell_header"]),
                Paragraph("Headline &amp; Summary", styles["cell_header"]),
                Paragraph("Source", styles["cell_header"]),
                Paragraph("Sentiment", styles["cell_header"]),
            ]]
            for art in news.articles[:15]:
                sum_txt = f"<br/>{_pdf_text(art.summary[:240])}" if art.summary else ""
                type_badge = " [Official]" if art.is_official else ""
                art_data.append([
                    Paragraph(_pdf_text(art.published_at[:10]), styles["cell"]),
                    Paragraph(f"{_pdf_link(art.headline, art.url)}{sum_txt}", styles["cell"]),
                    Paragraph(_pdf_text(art.source + type_badge), styles["cell"]),
                    Paragraph(_pdf_text((art.sentiment or "neutral").upper()), styles["cell_bold"]),
                ])
            art_tbl = Table(art_data, colWidths=[CONTENT_WIDTH * 0.12, CONTENT_WIDTH * 0.56, CONTENT_WIDTH * 0.20, CONTENT_WIDTH * 0.12], repeatRows=1)
            art_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SURFACE]),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(art_tbl)

        story.append(Paragraph(_pdf_text(news.disclaimer), styles["caveat"]))

    # ── Section E: Risk Assessment ────────────────────────────────────────────
    story.append(_section_divider("E. Risk Assessment", styles))
    story.append(Spacer(1, 5))
    if not risk.available:
        story.append(_callout_box(
            f"Risk Assessment Unavailable ({risk.status.upper()})",
            _pdf_text(risk.narrative or "Risk metrics could not be computed."),
            GRAY_BG, MUTED, styles,
        ))
    else:
        story.append(Paragraph(_pdf_text(risk.narrative), styles["body"]))
        risk_rows = [
            ("Overall Risk Level", (risk.risk_level or "N/A").replace("_", " ").upper()),
            ("Observations Count", str(risk.observations_count) if risk.observations_count is not None else "N/A"),
            ("Historical Volatility", _fmt_num(risk.historical_volatility, 2, "%")),
            ("Maximum Drawdown", _fmt_num(risk.maximum_drawdown_pct, 2, "%")),
        ]
        story.append(_kv_table(risk_rows, styles))
        if risk.volatility_period:
            story.append(Paragraph(f"Volatility Basis: {_pdf_text(risk.volatility_period)}", styles["caveat"]))
        if risk.financial_risks:
            story.append(Paragraph("Financial Risks", styles["sub_h"]))
            story.extend(_bullet_list(risk.financial_risks, styles))
        if risk.sector_risks:
            story.append(Paragraph("Industry &amp; Sector Risks", styles["sub_h"]))
            story.extend(_bullet_list(risk.sector_risks, styles))
        if risk.alternative_scenarios:
            story.append(Paragraph("Alternative Scenarios", styles["sub_h"]))
            story.extend(_bullet_list(risk.alternative_scenarios, styles))
        if risk.risk_basis:
            story.append(Paragraph(_pdf_text(risk.risk_basis), styles["caveat"]))

    # ── Section F: Conflicting Findings ───────────────────────────────────────
    story.append(_section_divider("F. Conflicting Findings", styles))
    story.append(Spacer(1, 5))
    c_bg = AMBER_BG if conf.has_conflicts else SURFACE
    c_border = AMBER_BORDER if conf.has_conflicts else BORDER
    c_title = (
        f"{conf.total_conflicts} Conflicting Finding(s) Identified"
        if conf.has_conflicts
        else "Cross-Agent Consistency Summary"
    )
    story.append(_callout_box(c_title, _pdf_text(conf.explanation), c_bg, c_border, styles))
    story.append(Spacer(1, 4))

    matrix_rows = [[
        Paragraph("Analysis Agent", styles["cell_header"]),
        Paragraph("Reported Signal / Condition", styles["cell_header"]),
        Paragraph("Cross-Check Status", styles["cell_header"]),
    ]]
    for ag_key, ag_label in (
        ("fundamental", "Fundamental Analysis"),
        ("technical", "Technical Analysis"),
        ("news", "News & Sentiment"),
        ("risk", "Risk Assessment"),
    ):
        checked_label = "Included" if ag_key in conf.checked_agents else "Unavailable / Skipped"
        matrix_rows.append([
            Paragraph(_pdf_text(ag_label), styles["cell_bold"]),
            Paragraph(_pdf_text(conf.signal_matrix.get(ag_key) or "N/A"), styles["cell"]),
            Paragraph(_pdf_text(checked_label), styles["cell"]),
        ])
    m_tbl = Table(matrix_rows, colWidths=[CONTENT_WIDTH * 0.30, CONTENT_WIDTH * 0.42, CONTENT_WIDTH * 0.28], repeatRows=1)
    m_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SURFACE]),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(m_tbl)

    if conf.cross_agent_conflicts:
        story.append(Paragraph("Cross-Agent Signal Conflicts", styles["sub_h"]))
        story.extend(_bullet_list(conf.cross_agent_conflicts, styles))
    if conf.news_conflicts:
        story.append(Paragraph("Conflicting / Unconfirmed News Reports", styles["sub_h"]))
        story.extend(_bullet_list(conf.news_conflicts, styles))

    # ── Section G: Sources, Timestamps & Limitations ──────────────────────────
    story.append(_section_divider("G. Sources, Timestamps, and Limitations", styles))
    story.append(Spacer(1, 5))
    ts_rows = [
        ("Report Generated", generated_label),
        ("Data Retrieved", _fmt_timestamp(src_sec.data_retrieved_at)),
        ("Analysis Period", src_sec.analysis_period),
        ("Financial Period", src_sec.financial_reporting_period or "Unavailable"),
        ("Price Series Range", src_sec.price_date_range or "Unavailable"),
        ("Total Cited Sources", str(len(src_sec.sources))),
    ]
    story.append(_kv_table(ts_rows, styles))

    if src_sec.sources:
        story.append(Paragraph("Source References", styles["sub_h"]))
        src_data = [[
            Paragraph("Source", styles["cell_header"]),
            Paragraph("Type", styles["cell_header"]),
            Paragraph("Title / Reference", styles["cell_header"]),
            Paragraph("Published", styles["cell_header"]),
        ]]
        for s in src_sec.sources[:30]:
            title_cell = _pdf_link(s.title or s.source_name, s.url)
            src_data.append([
                Paragraph(_pdf_text(s.source_name), styles["cell_bold"]),
                Paragraph(_pdf_text(s.source_type.replace("_", " ").title()), styles["cell"]),
                Paragraph(title_cell, styles["cell"]),
                Paragraph(_pdf_text((s.published_at or "—")[:10]), styles["cell"]),
            ])
        s_tbl = Table(src_data, colWidths=[CONTENT_WIDTH * 0.20, CONTENT_WIDTH * 0.16, CONTENT_WIDTH * 0.52, CONTENT_WIDTH * 0.12], repeatRows=1)
        s_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SURFACE]),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(s_tbl)

    if src_sec.missing_sections:
        story.append(Paragraph("Missing or Incomplete Information", styles["sub_h"]))
        story.extend(_bullet_list(src_sec.missing_sections, styles))
    if src_sec.data_limitations:
        story.append(Paragraph("Data Limitations", styles["sub_h"]))
        story.extend(_bullet_list(src_sec.data_limitations, styles))
    if src_sec.warnings:
        story.append(Paragraph("Analysis Warnings", styles["sub_h"]))
        story.extend(_bullet_list(src_sec.warnings, styles))
    if src_sec.uncertainty_notes:
        story.append(Paragraph("Uncertainty Notes", styles["sub_h"]))
        story.extend(_bullet_list(src_sec.uncertainty_notes, styles))

    story.append(Spacer(1, 8))
    story.append(_callout_box("Disclaimer", _pdf_text(src_sec.disclaimer), SURFACE, NAVY, styles))

    def _canvas_factory(*args, **kwargs):
        return _NumberedReportCanvas(
            *args,
            ticker_label=f"{ov.company_name} ({ov.ticker})",
            generated_label=generated_label,
            **kwargs,
        )

    pdf.build(story, canvasmaker=_canvas_factory)
    return buf.getvalue()


# ── Markdown Exporter ─────────────────────────────────────────────────────────

def export_report_to_markdown(doc: ResearchReportDocument) -> str:
    """Renders a complete Module 8 ResearchReportDocument as GitHub-flavored Markdown."""
    ov = doc.company_overview
    fund = doc.fundamental_analysis
    tech = doc.technical_analysis
    news = doc.news_and_sentiment
    risk = doc.risk_assessment
    conf = doc.conflicting_findings
    src_sec = doc.sources_and_limitations

    lines: List[str] = []
    lines.append(f"# Stock Research Report: {ov.company_name} ({ov.ticker})")
    lines.append("")
    lines.append(
        f"**Exchange/Market:** {ov.exchange or ov.market} | "
        f"**Analysis Period:** {ov.analysis_period} | "
        f"**Workflow Status:** {doc.workflow_status.upper()} | "
        f"**Completeness:** {doc.report_completeness.replace('_', ' ').title()}  "
    )
    lines.append(
        f"**Report Generated:** {_fmt_timestamp(src_sec.report_generated_at)} | "
        f"**Data Retrieved:** {_fmt_timestamp(src_sec.data_retrieved_at)} | "
        f"**Narrative Engine:** {doc.narrative_engine}"
    )
    lines.append("")
    lines.append("## Executive Summary")
    lines.append("")
    lines.append(doc.executive_summary)
    lines.append("")
    lines.append("| Dimension | Signal / Condition | Status |")
    lines.append("| --- | --- | --- |")
    for ag_key, ag_label in (
        ("fundamental", "Fundamental Analysis"),
        ("technical", "Technical Analysis"),
        ("news", "News & Sentiment"),
        ("risk", "Risk Assessment"),
    ):
        st = "Included" if ag_key in conf.checked_agents else "Unavailable / Skipped"
        lines.append(f"| {ag_label} | {_md_cell(conf.signal_matrix.get(ag_key) or 'N/A')} | {st} |")
    lines.append("")

    # A. Company Overview
    lines.append("## A. Company Overview")
    lines.append("")
    price_range = (
        f"{ov.price_date_start} to {ov.price_date_end} ({ov.trading_days_count} trading days)"
        if ov.price_date_start and ov.price_date_end
        else "Unavailable"
    )
    lines.append("| Field | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Company Name | {_md_cell(ov.company_name)} |")
    lines.append(f"| Ticker Symbol | {_md_cell(ov.yf_symbol or ov.ticker)} |")
    lines.append(f"| Exchange / Market | {_md_cell(ov.exchange or ov.market)} |")
    lines.append(f"| Sector | {_md_cell(ov.sector or 'Unavailable')} |")
    lines.append(f"| Industry | {_md_cell(ov.industry or 'Unavailable')} |")
    lines.append(f"| Currency | {_md_cell(ov.currency or 'N/A')} |")
    lines.append(f"| Market Cap | {_md_cell(_fmt_money(ov.market_cap, ov.currency))} |")
    lines.append(f"| Report Generation Date | {_md_cell(_fmt_timestamp(ov.report_generated_at))} |")
    lines.append(f"| Analysis Period | {_md_cell(ov.analysis_period)} |")
    lines.append(f"| Price Date Range | {_md_cell(price_range)} |")
    if ov.website and _safe_url(ov.website):
        lines.append(f"| Official Website | {_md_link(ov.website, ov.website)} |")
    lines.append("")
    if ov.description:
        lines.append(f"**Business Description:** {ov.description}")
    else:
        lines.append("_Company business description is unavailable from the retrieved profile source._")
    lines.append("")

    # B. Fundamental Analysis
    lines.append("## B. Fundamental Analysis")
    lines.append("")
    lines.append(fund.narrative or "")
    lines.append("")
    if fund.available:
        lines.append("| Metric | Value |")
        lines.append("| --- | --- |")
        lines.append(f"| Fundamental Signal | {_md_cell(fund.signal)} |")
        lines.append(f"| Reporting Period | {_md_cell(fund.reporting_period)} |")
        lines.append(f"| Revenue | {_md_cell(_fmt_money(fund.revenue, fund.currency))} |")
        lines.append(f"| Net Income | {_md_cell(_fmt_money(fund.net_income, fund.currency))} |")
        lines.append(f"| Revenue Growth (YoY) | {_fmt_cell_num(fund.revenue_growth_pct, '%')} |")
        lines.append(f"| Earnings Growth (YoY) | {_fmt_cell_num(fund.earnings_growth_pct, '%')} |")
        lines.append(f"| Net Profit Margin | {_fmt_cell_num(fund.net_margin_pct, '%')} |")
        lines.append(f"| Return on Equity (ROE) | {_fmt_cell_num(fund.roe, '%')} |")
        lines.append(f"| P/E Ratio | {_fmt_cell_num(fund.pe_ratio)} |")
        lines.append(f"| P/B Ratio | {_fmt_cell_num(fund.pb_ratio)} |")
        lines.append(f"| Total Assets | {_md_cell(_fmt_money(fund.total_assets, fund.currency))} |")
        lines.append(f"| Total Debt | {_md_cell(_fmt_money(fund.total_debt, fund.currency))} |")
        lines.append(f"| Shareholders' Equity | {_md_cell(_fmt_money(fund.shareholders_equity, fund.currency))} |")
        lines.append(f"| Debt / Assets | {_fmt_num(fund.debt_to_assets, 4)} |")
        lines.append(f"| Debt / Equity | {_fmt_num(fund.debt_to_equity, 4)} |")
        lines.append(f"| Asset Turnover | {_fmt_num(fund.asset_turnover, 4)} |")
        lines.append("")
        if fund.historical_comparison:
            lines.append(f"**Historical Performance:** {fund.historical_comparison}")
            lines.append("")
        if fund.peer_comparison:
            lines.append(f"**Peer Comparison:** {fund.peer_comparison}")
            lines.append("")
        if fund.threshold_basis:
            lines.append(f"_{fund.threshold_basis}_")
            lines.append("")

    # C. Technical Analysis
    lines.append("## C. Technical Analysis")
    lines.append("")
    lines.append(tech.narrative or "")
    lines.append("")
    if tech.available:
        ts = tech.trend_summary
        lines.append("| Indicator / Metric | Value |")
        lines.append("| --- | --- |")
        lines.append(f"| Technical Condition | {_md_cell((tech.signal or 'N/A').upper())} |")
        lines.append(f"| SMA (Primary / 20) | {_fmt_num(tech.sma)} |")
        lines.append(f"| SMA (5 / 50) | {_fmt_num(tech.sma_5)} / {_fmt_num(tech.sma_50)} |")
        lines.append(f"| EMA (12) | {_fmt_num(tech.ema)} |")
        lines.append(f"| RSI (14) | {_fmt_num(tech.rsi)}{f' ({ts.rsi_zone})' if ts and ts.rsi_zone and tech.rsi is not None else ''} |")
        lines.append(f"| MACD (12, 26) | {_fmt_num(tech.macd, 4)} |")
        lines.append(f"| MACD Signal | {_fmt_num(tech.macd_signal, 4)} |")
        lines.append(f"| MACD Histogram | {_fmt_num(tech.macd_histogram, 4)} |")
        lines.append(f"| Historical Volatility (Annualized) | {_fmt_num(tech.historical_volatility, 2, '%')} |")
        if ts and ts.start_close is not None:
            lines.append(f"| Period Change | {_fmt_num(ts.period_change_abs)} ({_fmt_num(ts.period_change_pct, 2, '%')}) |")
            lines.append(f"| Period High / Low | {_fmt_num(ts.period_high)} / {_fmt_num(ts.period_low)} |")
            lines.append(f"| Trading Days Analyzed | {ts.trading_days} |")
        lines.append("")

        recent = [r for r in (tech.series or []) if isinstance(r, dict)][-10:]
        if recent:
            lines.append("### Recent Price & Indicator Snapshot (Last 10 Trading Days)")
            lines.append("")
            lines.append("| Date | Close | Volume | SMA(20) | EMA(12) | RSI(14) | MACD |")
            lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
            for row in recent:
                vol_num = _safe_float(row.get("volume"))
                vol_txt = f"{vol_num:,.0f}" if vol_num is not None else "N/A"
                lines.append(
                    f"| {_md_cell(str(row.get('date') or '')[:10])} "
                    f"| {_fmt_num(_safe_float(row.get('close')))} "
                    f"| {vol_txt} "
                    f"| {_fmt_num(_safe_float(row.get('SMA_20')))} "
                    f"| {_fmt_num(_safe_float(row.get('EMA_12')))} "
                    f"| {_fmt_num(_safe_float(row.get('RSI_14')))} "
                    f"| {_fmt_num(_safe_float(row.get('MACD')), 4)} |"
                )
            lines.append("")
            lines.append("_Note: Visual Price, SMA/EMA, RSI, MACD, and Trading Volume charts are available in the interactive web report and downloadable PDF._")
            lines.append("")

        lines.append(f"> **Important:** {tech.caveat}")
        lines.append("")

    # D. News and Sentiment Summary
    lines.append("## D. News and Sentiment Summary")
    lines.append("")
    lines.append(news.narrative or "")
    lines.append("")
    if news.available:
        lines.append(
            f"- **Overall Sentiment:** {(news.overall_sentiment or 'N/A').upper()}"
            f"{f' (Score: {news.sentiment_score:+.2f})' if news.sentiment_score is not None else ''}"
        )
        lines.append(
            f"- **Article Breakdown:** {news.total_articles} total "
            f"({news.positive_count} positive, {news.negative_count} negative, {news.neutral_count} neutral)"
        )
        lines.append(
            f"- **Source Breakdown:** {news.official_announcements_count} official announcement(s), "
            f"{news.news_reports_count} news report(s)"
        )
        lines.append("")

        if news.corporate_events:
            lines.append("### Corporate Events & Announcements")
            lines.append("")
            for ev in news.corporate_events:
                link_txt = _md_link(ev.headline, ev.url)
                lines.append(
                    f"- **[{_md_cell(ev.event_type)} | {ev.importance.upper()} | {ev.sentiment.upper()}]** "
                    f"{link_txt} — _{_md_cell(ev.source)}_ ({_md_cell(ev.published_at[:10])})"
                )
                if ev.summary:
                    lines.append(f"  - Summary: {ev.summary}")
                if ev.relevance_explanation:
                    lines.append(f"  - Relevance: {ev.relevance_explanation}")
            lines.append("")

        if news.articles:
            lines.append("### Recent Financial News")
            lines.append("")
            lines.append("| Date | Headline | Source | Type | Sentiment |")
            lines.append("| --- | --- | --- | --- | --- |")
            for art in news.articles:
                kind = "Official" if art.is_official else "News"
                lines.append(
                    f"| {_md_cell(art.published_at[:10])} "
                    f"| {_md_link(art.headline, art.url)} "
                    f"| {_md_cell(art.source)} "
                    f"| {kind} "
                    f"| {_md_cell((art.sentiment or 'neutral').upper())} |"
                )
            lines.append("")

        lines.append(f"_{news.disclaimer}_")
        lines.append("")

    # E. Risk Assessment
    lines.append("## E. Risk Assessment")
    lines.append("")
    lines.append(risk.narrative or "")
    lines.append("")
    if risk.available:
        lines.append("| Metric | Value |")
        lines.append("| --- | --- |")
        lines.append(f"| Overall Risk Level | {_md_cell((risk.risk_level or 'N/A').replace('_', ' ').upper())} |")
        lines.append(f"| Historical Volatility | {_fmt_num(risk.historical_volatility, 2, '%')} |")
        lines.append(f"| Maximum Drawdown | {_fmt_num(risk.maximum_drawdown_pct, 2, '%')} |")
        lines.append(f"| Volatility Basis | {_md_cell(risk.volatility_period)} |")
        lines.append(f"| Observations Count | {risk.observations_count if risk.observations_count is not None else 'N/A'} |")
        lines.append("")

        if risk.financial_risks:
            lines.append("### Financial Risks")
            lines.append("")
            for item in risk.financial_risks:
                lines.append(f"- {item}")
            lines.append("")
        if risk.sector_risks:
            lines.append("### Industry & Sector Risks")
            lines.append("")
            for item in risk.sector_risks:
                lines.append(f"- {item}")
            lines.append("")
        if risk.alternative_scenarios:
            lines.append("### Alternative Scenarios")
            lines.append("")
            for item in risk.alternative_scenarios:
                lines.append(f"- {item}")
            lines.append("")
        if risk.risk_basis:
            lines.append(f"_{risk.risk_basis}_")
            lines.append("")

    # F. Conflicting Findings
    lines.append("## F. Conflicting Findings")
    lines.append("")
    lines.append(conf.explanation)
    lines.append("")
    if conf.cross_agent_conflicts:
        lines.append("### Cross-Agent Conflicts")
        lines.append("")
        for item in conf.cross_agent_conflicts:
            lines.append(f"- {item}")
        lines.append("")
    if conf.news_conflicts:
        lines.append("### Conflicting / Unconfirmed News Reports")
        lines.append("")
        for item in conf.news_conflicts:
            lines.append(f"- {item}")
        lines.append("")

    # G. Sources, Timestamps, and Limitations
    lines.append("## G. Sources, Timestamps, and Limitations")
    lines.append("")
    lines.append(f"- **Report Generated:** {_fmt_timestamp(src_sec.report_generated_at)}")
    lines.append(f"- **Data Retrieved:** {_fmt_timestamp(src_sec.data_retrieved_at)}")
    lines.append(f"- **Analysis Period:** {src_sec.analysis_period}")
    lines.append(f"- **Financial Reporting Period:** {src_sec.financial_reporting_period or 'Unavailable'}")
    lines.append(f"- **Price Date Range:** {src_sec.price_date_range or 'Unavailable'}")
    lines.append("")

    if src_sec.sources:
        lines.append("### Source References")
        lines.append("")
        lines.append("| Source | Type | Title / Reference | Publication Date | Retrieved At |")
        lines.append("| --- | --- | --- | --- | --- |")
        for s in src_sec.sources:
            ref = _md_link(s.title or s.source_name, s.url)
            lines.append(
                f"| {_md_cell(s.source_name)} "
                f"| {_md_cell(s.source_type.replace('_', ' ').title())} "
                f"| {ref} "
                f"| {_md_cell((s.published_at or '—')[:10])} "
                f"| {_md_cell(_fmt_timestamp(s.retrieved_at))} |"
            )
        lines.append("")

    if src_sec.missing_sections:
        lines.append("### Missing or Incomplete Information")
        lines.append("")
        for item in src_sec.missing_sections:
            lines.append(f"- {item}")
        lines.append("")
    if src_sec.data_limitations:
        lines.append("### Data Limitations")
        lines.append("")
        for item in src_sec.data_limitations:
            lines.append(f"- {item}")
        lines.append("")
    if src_sec.warnings:
        lines.append("### Warnings")
        lines.append("")
        for item in src_sec.warnings:
            lines.append(f"- {item}")
        lines.append("")
    if src_sec.uncertainty_notes:
        lines.append("### Uncertainty Notes")
        lines.append("")
        for item in src_sec.uncertainty_notes:
            lines.append(f"- {item}")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(f"**Disclaimer:** {src_sec.disclaimer}")
    lines.append("")
    return "\n".join(lines)


def _fmt_cell_num(val: Optional[float], suffix: str = "") -> str:
    return _fmt_num(val, 2, suffix)
