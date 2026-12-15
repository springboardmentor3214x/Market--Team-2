from typing import List

from backend.app.agents.technical_analysis.conditions import evaluate_conditions
from backend.app.agents.technical_analysis.indicators import calculate_indicators
from backend.app.schemas.technical import (
    TechnicalAnalysisRequest,
    TechnicalAnalysisResponse,
)


TECHNICAL_METHODOLOGY_DOC = (
    "Canonical indicator engine: SMA(5, 20, 50), EMA(12, 26), Wilder RSI(14), "
    "MACD(12, 26, 9) with Histogram, and 20-day annualized log-return volatility (%). "
    "Indicators describe historical market conditions and are not guaranteed predictions."
)


class TechnicalAgentService:
    """
    Module 3/4 Technical Analysis Agent delegating to the canonical
    technical_analysis indicator and condition engine.
    """

    def analyze(
        self,
        request: TechnicalAnalysisRequest,
        historical_data: list,
    ) -> TechnicalAnalysisResponse:
        if not historical_data:
            return TechnicalAnalysisResponse(
                ticker=request.ticker,
                signal="insufficient_data",
                methodology=TECHNICAL_METHODOLOGY_DOC,
                warnings=["No historical stock data available."],
                data_limitations=["Technical indicators cannot be calculated."],
            )

        try:
            indicator_series = calculate_indicators(
                historical_data,
                sma_period=request.sma_period,
                ema_period=request.ema_period,
                rsi_period=request.rsi_period,
            )
        except ValueError as exc:
            return TechnicalAnalysisResponse(
                ticker=request.ticker,
                signal="insufficient_data",
                methodology=TECHNICAL_METHODOLOGY_DOC,
                warnings=[str(exc)],
                data_limitations=["Historical OHLCV dataset failed technical validation."],
            )

        min_required = max(request.sma_period, request.ema_period, request.rsi_period, 26)
        if len(indicator_series) < min_required:
            return TechnicalAnalysisResponse(
                ticker=request.ticker,
                signal="insufficient_data",
                methodology=TECHNICAL_METHODOLOGY_DOC,
                series=indicator_series,
                warnings=[
                    f"Only {len(indicator_series)} trading day(s) available; at least {min_required} required for requested SMA({request.sma_period})/EMA({request.ema_period})/RSI({request.rsi_period})/MACD."
                ],
                data_limitations=["Insufficient historical observations for reliable indicator signals."],
            )

        summary = evaluate_conditions(indicator_series)
        latest = indicator_series[-1]

        limitations: List[str] = []
        if latest.get("SMA_50") is None:
            limitations.append(
                f"50-day SMA requires 50 trading days (only {len(indicator_series)} available)."
            )

        overall_cond = str(summary.get("overall_condition") or "Neutral").lower()
        if overall_cond == "bullish":
            signal = "bullish"
        elif overall_cond == "bearish":
            signal = "bearish"
        else:
            signal = "neutral"

        sma_key = f"SMA_{request.sma_period}"
        ema_key = f"EMA_{request.ema_period}"
        rsi_key = f"RSI_{request.rsi_period}"

        close_val = latest.get("close")
        sma_val = latest.get(sma_key)
        ema_val = latest.get(ema_key)
        rsi_val = latest.get(rsi_key)
        macd_val = latest.get("MACD")
        macd_sig_val = latest.get("MACD_Signal")

        # Build period-accurate technical condition explanations reflecting custom periods (F07)
        explanation_parts: List[str] = []
        if close_val is not None and sma_val is not None:
            rel = "above" if close_val > sma_val else "below"
            explanation_parts.append(
                f"Closing price ({round(float(close_val), 2)}) is {rel} SMA({request.sma_period}) ({round(float(sma_val), 2)})."
            )
        if close_val is not None and ema_val is not None:
            rel = "above" if close_val > ema_val else "below"
            explanation_parts.append(
                f"Closing price is {rel} EMA({request.ema_period}) ({round(float(ema_val), 2)})."
            )
        if rsi_val is not None:
            rsi_num = round(float(rsi_val), 2)
            zone = "overbought (>70)" if rsi_num > 70 else ("oversold (<30)" if rsi_num < 30 else "neutral (30-70)")
            explanation_parts.append(f"RSI({request.rsi_period}) is {rsi_num} ({zone}).")
        if macd_val is not None and macd_sig_val is not None:
            rel = "above" if macd_val > macd_sig_val else "below"
            explanation_parts.append(f"MACD(12,26) is {rel} Signal(9).")
        if summary.get("trend_description"):
            explanation_parts.append(summary["trend_description"])
        explanation_parts.append(
            "These indicators describe historical technical conditions and are not guaranteed predictions."
        )

        return TechnicalAnalysisResponse(
            ticker=request.ticker,
            sma=round(float(latest[sma_key]), 4) if latest.get(sma_key) is not None else None,
            sma_5=round(float(latest["SMA_5"]), 4) if latest.get("SMA_5") is not None else None,
            sma_50=round(float(latest["SMA_50"]), 4) if latest.get("SMA_50") is not None else None,
            ema=round(float(latest[ema_key]), 4) if latest.get(ema_key) is not None else None,
            rsi=round(float(latest[rsi_key]), 4) if latest.get(rsi_key) is not None else None,
            macd=round(float(latest["MACD"]), 4) if latest.get("MACD") is not None else None,
            macd_signal=round(float(latest["MACD_Signal"]), 4) if latest.get("MACD_Signal") is not None else None,
            macd_histogram=round(float(latest["MACD_Histogram"]), 4) if latest.get("MACD_Histogram") is not None else None,
            historical_volatility=(
                round(float(latest["Historical_Volatility_20"]), 4)
                if latest.get("Historical_Volatility_20") is not None
                else None
            ),
            signal=signal,  # type: ignore[arg-type]
            explanation=" ".join(explanation_parts),
            methodology=TECHNICAL_METHODOLOGY_DOC,
            series=indicator_series,
            warnings=[],
            data_limitations=limitations,
        )


technical_agent = TechnicalAgentService()
