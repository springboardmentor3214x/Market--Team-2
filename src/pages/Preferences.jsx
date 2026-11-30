
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "../services/api";
import "./Preferences.css";

function Preferences() {
  const navigate = useNavigate();

  const [market, setMarket] = useState("NSE");
  const [period, setPeriod] = useState("3 months");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    const fetchPreferences = async () => {
      try {
        const response = await api.get("/preferences");

        setMarket(response.data.market || "NSE");
        setPeriod(response.data.period || "3 months");
      } catch (error) {
        console.error("Error fetching preferences:", error);
        setError("Unable to load preferences.");
      } finally {
        setLoading(false);
      }
    };

    fetchPreferences();
  }, []);

  const savePreferences = async () => {
    setSaving(true);
    setError("");
    setSuccess("");

    try {
      await api.put("/preferences", {
        market,
        period,
      });

      setSuccess("Preferences saved successfully!");
    } catch (error) {
      console.error("Error saving preferences:", error);
      setError(
        error.response?.data?.detail ||
        "Unable to save preferences. Please try again."
      );
    } finally {
      setSaving(false);
    }
  };

  const markets = [
    { value: "NSE", name: "National Stock Exchange", region: "India" },
    { value: "BSE", name: "Bombay Stock Exchange", region: "India" },
    { value: "NYSE", name: "New York Stock Exchange", region: "USA" },
    { value: "NASDAQ", name: "NASDAQ Stock Market", region: "USA" },
  ];

  const periods = [
    { value: "1 month", label: "1 Month", description: "Short-term view" },
    { value: "3 months", label: "3 Months", description: "Quarterly view" },
    { value: "6 months", label: "6 Months", description: "Medium-term view" },
    { value: "1 year", label: "1 Year", description: "Long-term view" },
  ];

  return (
    <div className="preferences-page">
      <header className="preferences-topbar">
        <div className="preferences-brand">
          <div className="preferences-brand-icon">M</div>
          <span>Market Research AI</span>
        </div>

        <button
          className="preferences-back-button"
          onClick={() => navigate("/dashboard")}
        >
          ← Dashboard
        </button>
      </header>

      <main className="preferences-main">
        <section className="preferences-hero">
          <div>
            <span className="preferences-eyebrow">PERSONALIZATION</span>
            <h1>Research Preferences</h1>
            <p>
              Customize your default stock market and analysis
              period for your research workspace.
            </p>
          </div>

          <div className="preferences-hero-icon">⚙</div>
        </section>

        {loading ? (
          <div className="preferences-state">
            <div className="preferences-spinner"></div>
            <h3>Loading your preferences...</h3>
          </div>
        ) : (
          <section className="preferences-content">
            <div className="preferences-section-heading">
              <h2>Workspace Settings</h2>
              <p>Choose the settings you want to use by default.</p>
            </div>

            <div className="preferences-field">
              <div className="preferences-field-heading">
                <div className="preferences-field-icon">▤</div>
                <div>
                  <h3>Preferred Stock Market</h3>
                  <p>Select the exchange you usually research.</p>
                </div>
              </div>

              <div className="preferences-market-grid">
                {markets.map((item) => (
                  <button
                    type="button"
                    key={item.value}
                    className={`preferences-market-option ${
                      market === item.value ? "selected" : ""
                    }`}
                    onClick={() => {
                      setMarket(item.value);
                      setSuccess("");
                    }}
                  >
                    <span className="preferences-market-code">
                      {item.value}
                    </span>
                    <span className="preferences-market-name">
                      {item.name}
                    </span>
                    <span className="preferences-market-region">
                      {item.region}
                    </span>
                    {market === item.value && (
                      <span className="preferences-check">✓</span>
                    )}
                  </button>
                ))}
              </div>
            </div>

            <div className="preferences-divider"></div>

            <div className="preferences-field">
              <div className="preferences-field-heading">
                <div className="preferences-field-icon">◷</div>
                <div>
                  <h3>Default Analysis Period</h3>
                  <p>Choose the time range for your stock analysis.</p>
                </div>
              </div>

              <div className="preferences-period-grid">
                {periods.map((item) => (
                  <button
                    type="button"
                    key={item.value}
                    className={`preferences-period-option ${
                      period === item.value ? "selected" : ""
                    }`}
                    onClick={() => {
                      setPeriod(item.value);
                      setSuccess("");
                    }}
                  >
                    <span>{item.label}</span>
                    <small>{item.description}</small>
                    {period === item.value && (
                      <span className="preferences-period-check">✓</span>
                    )}
                  </button>
                ))}
              </div>
            </div>

            {error && (
              <div className="preferences-message error">
                {error}
              </div>
            )}

            {success && (
              <div className="preferences-message success">
                ✓ {success}
              </div>
            )}

            <div className="preferences-save-area">
              <p>Your changes are saved to your account.</p>
              <button
                className="preferences-save-button"
                onClick={savePreferences}
                disabled={saving}
              >
                {saving ? "Saving..." : "Save Preferences →"}
              </button>
            </div>
          </section>
        )}

        <footer className="preferences-footer">
          <span>Market Research AI</span>
          <span>Personalize your research experience.</span>
        </footer>
      </main>
    </div>
  );
}

export default Preferences;
