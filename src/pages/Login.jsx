
import { useState } from "react";
import axios from "axios";
import { Link, useNavigate } from "react-router-dom";
import "./Login.css";

function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const navigate = useNavigate();

  const handleLogin = async (e) => {
    e.preventDefault();
    setError("");

    try {
      setLoading(true);

      const response = await axios.post(
        "http://localhost:8000/login",
        {
          email,
          password,
        }
      );

      const token = response.data.access_token;

      sessionStorage.setItem("token", token);

      navigate("/dashboard");
    } catch (error) {
      setError(
        error.response?.data?.detail || "Invalid credentials. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-card">

        {/* Left welcome panel */}
        <div className="login-welcome">
          <div className="login-brand">
            <div className="brand-icon">M</div>
            <span>Market Research AI</span>
          </div>

          <div className="welcome-content">
            <span className="welcome-tag">SMARTER MARKET INSIGHTS</span>

            <h1>
              Research smarter.
              <br />
              <span>Invest informed.</span>
            </h1>

            <p>
              Your intelligent workspace for stock research,
              market analysis, and financial insights.
            </p>

            <div className="market-visual">
              <div className="market-visual-header">
                <span>MARKET INSIGHTS</span>
                <span className="live-indicator">● ANALYTICS</span>
              </div>

              <div className="chart-bars">
                {[35, 50, 42, 65, 54, 78, 68, 92, 76, 100, 85, 115].map(
                  (height, index) => (
                    <div
                      key={index}
                      className="chart-bar"
                      style={{ height: `${height}px` }}
                    />
                  )
                )}
              </div>

              <div className="chart-footer">
                <span>Data-driven research</span>
                <span>AI-powered analysis</span>
              </div>
            </div>
          </div>

          <p className="welcome-footer">
            Explore markets with clarity and confidence.
          </p>
        </div>

        {/* Right login form */}
        <div className="login-form-section">
          <div className="login-form-content">
            <div className="mobile-brand">
              <div className="brand-icon">M</div>
              <span>Market Research AI</span>
            </div>

            <span className="form-eyebrow">WELCOME BACK</span>

            <h2>Sign in to your account</h2>

            <p className="form-description">
              Enter your credentials to continue your research.
            </p>

            <form onSubmit={handleLogin}>
              <div className="login-field">
                <label htmlFor="login-email">Email address</label>

                <input
                  id="login-email"
                  type="email"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  autoComplete="email"
                  required
                />
              </div>

              <div className="login-field">
                <label htmlFor="login-password">Password</label>

                <div className="password-input-wrapper">
                  <input
                    id="login-password"
                    type={showPassword ? "text" : "password"}
                    placeholder="Enter your password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete="current-password"
                    required
                  />

                  <button
                    type="button"
                    className="password-toggle"
                    onClick={() => setShowPassword(!showPassword)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
              </div>

              {error && (
                <div className="login-error" role="alert">
                  <span>!</span>
                  {error}
                </div>
              )}

              <button
                type="submit"
                className="login-submit"
                disabled={loading}
              >
                {loading ? (
                  <>
                    <span className="login-spinner" />
                    Signing in...
                  </>
                ) : (
                  <>
                    Sign In <span>→</span>
                  </>
                )}
              </button>
            </form>

            <div className="login-divider">
              <span>NEW TO MARKET RESEARCH AI?</span>
            </div>

            <p className="register-prompt">
              Don't have an account?{" "}
              <Link to="/register">Create an account</Link>
            </p>

            <p className="login-security">
              Your research workspace, all in one place.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

export default Login;
