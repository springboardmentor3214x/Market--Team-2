
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "../services/api";
import "./Watchlist.css";

function Watchlist() {
  const navigate = useNavigate();

  const [stocks, setStocks] = useState([]);
  const [symbol, setSymbol] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [adding, setAdding] = useState(false);
  const [removingId, setRemovingId] = useState(null);

  const fetchStocks = async () => {
    try {
      setLoading(true);
      setError("");

      const response = await api.get("/watchlist");
      setStocks(Array.isArray(response.data) ? response.data : []);
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to load your watchlist."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchStocks();
  }, []);

  const addStock = async (event) => {
    event.preventDefault();

    const stockSymbol = symbol.trim().toUpperCase();

    if (!stockSymbol) {
      setError("Please enter a stock symbol.");
      return;
    }

    if (!/^[A-Z0-9.-]{1,20}$/.test(stockSymbol)) {
      setError("Please enter a valid stock symbol.");
      return;
    }

    try {
      setAdding(true);
      setError("");

      await api.post("/watchlist", {
        symbol: stockSymbol,
      });

      setSymbol("");
      await fetchStocks();
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to add this stock."
      );
    } finally {
      setAdding(false);
    }
  };

  const removeStock = async (id) => {
    try {
      setRemovingId(id);
      setError("");

      await api.delete(`/watchlist/${id}`);
      await fetchStocks();
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to remove this stock."
      );
    } finally {
      setRemovingId(null);
    }
  };

  return (
    <div className="watchlist-page">
      <header className="watchlist-topbar">
        <div className="watchlist-brand">
          <div className="watchlist-brand-icon">M</div>
          <span>Market Research AI</span>
        </div>

        <button
          className="watchlist-back-button"
          onClick={() => navigate("/dashboard")}
        >
          ← Dashboard
        </button>
      </header>

      <main className="watchlist-main">
        <section className="watchlist-hero">
          <div>
            <span className="watchlist-eyebrow">YOUR INVESTMENT WORKSPACE</span>
            <h1>My Watchlist</h1>
            <p>
              Keep your favourite companies organized in one place
              and access them whenever you need.
            </p>
          </div>

          <div className="watchlist-hero-icon">☆</div>
        </section>

        <section className="watchlist-summary">
          <div className="watchlist-summary-card">
            <div className="watchlist-summary-icon">☆</div>
            <div>
              <span>Saved Companies</span>
              <h2>{stocks.length}</h2>
            </div>
          </div>

          <div className="watchlist-summary-card">
            <div className="watchlist-summary-icon">⌕</div>
            <div>
              <span>Watchlist Status</span>
              <h2>{loading ? "Loading" : "Updated"}</h2>
            </div>
          </div>
        </section>

        <section className="watchlist-content">
          <div className="watchlist-heading">
            <div>
              <h2>Add a Company</h2>
              <p>Enter a stock symbol to save it to your watchlist.</p>
            </div>
          </div>

          <form className="watchlist-add-form" onSubmit={addStock}>
            <div className="watchlist-input-wrap">
              <span>⌕</span>
              <input
                type="text"
                placeholder="Enter stock symbol (e.g. INFY, TCS, AAPL)"
                value={symbol}
                onChange={(event) => setSymbol(event.target.value)}
                maxLength={20}
                disabled={adding}
              />
            </div>

            <button type="submit" disabled={adding || loading}>
              {adding ? "Adding..." : "+ Add to Watchlist"}
            </button>
          </form>

          {error && (
            <div className="watchlist-error">
              <span>!</span>
              {error}
            </div>
          )}

          <div className="watchlist-list-heading">
            <div>
              <h2>Saved Companies</h2>
              <p>Your currently saved stock symbols.</p>
            </div>

            <button
              className="watchlist-refresh"
              onClick={fetchStocks}
              disabled={loading}
            >
              ↻ Refresh
            </button>
          </div>

          {loading ? (
            <div className="watchlist-state">
              <div className="watchlist-spinner"></div>
              <h3>Loading your watchlist...</h3>
              <p>Please wait while we retrieve your saved companies.</p>
            </div>
          ) : stocks.length === 0 ? (
            <div className="watchlist-state">
              <div className="watchlist-empty-icon">☆</div>
              <h3>Your Watchlist Is Empty</h3>
              <p>
                Add your first company using its stock symbol above.
              </p>
              <button
                onClick={() => navigate("/stock-research")}
              >
                Explore Stocks →
              </button>
            </div>
          ) : (
            <div className="watchlist-list">
              {stocks.map((stock) => (
                <article className="watchlist-item" key={stock.id}>
                  <div className="watchlist-stock-icon">
                    {stock.symbol?.charAt(0)?.toUpperCase() || "S"}
                  </div>

                  <div className="watchlist-stock-details">
                    <h3>{stock.symbol}</h3>
                    <p>Stock Symbol</p>
                  </div>

                  <span className="watchlist-saved-label">
                    <span></span>
                    Saved
                  </span>

                  <button
                    className="watchlist-research-button"
                    onClick={() => navigate("/stock-research")}
                  >
                    Research
                  </button>

                  <button
                    className="watchlist-remove-button"
                    onClick={() => removeStock(stock.id)}
                    disabled={removingId === stock.id}
                  >
                    {removingId === stock.id ? "Removing..." : "Remove"}
                  </button>
                </article>
              ))}
            </div>
          )}
        </section>

        <footer className="watchlist-footer">
          <span>Market Research AI</span>
          <span>Organize your stock research in one place.</span>
        </footer>
      </main>
    </div>
  );
}

export default Watchlist;
