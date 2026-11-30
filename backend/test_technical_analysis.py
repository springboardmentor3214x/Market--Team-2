
from backend.app.agents.technical_analysis.service import (
    run_technical_analysis
)


if __name__ == "__main__":
    print("Starting Technical Analysis Agent...")

    try:
        result = run_technical_analysis("IBM")

        print("\n========== TECHNICAL ANALYSIS ==========")
        print("Stock:", result.symbol)
        print("Data Source:", result.data_source)
        print("Records:", result.record_count)

        print("\n========== LATEST SUMMARY ==========")
        print(result.summary.model_dump())

        print("\n========== LATEST INDICATORS ==========")
        latest = result.historical_data[-1]
        print(latest.model_dump(by_alias=True))

        print("\nAgent executed successfully!")

    except Exception as error:
        print("\nAgent execution failed:")
        print(str(error))
