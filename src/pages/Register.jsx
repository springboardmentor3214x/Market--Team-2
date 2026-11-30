
import { useState } from "react";
import axios from "axios";
import { Link, useNavigate } from "react-router-dom";
import "./Register.css";

function Register() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [message, setMessage] = useState("");
  const [isExistingUser, setIsExistingUser] = useState(false);
  const [isSuccess, setIsSuccess] = useState(false);
  const [loading, setLoading] = useState(false);

  const navigate = useNavigate();

  const passwordChecks = [
    password.length >= 8,
    /[A-Z]/.test(password),
    /[0-9]/.test(password),
    /[^A-Za-z0-9]/.test(password),
  ];

  const strength = passwordChecks.filter(Boolean).length;

  const strengthLabels = ["", "Weak", "Fair", "Good", "Strong"];

  const handleRegister = async (e) => {
    e.preventDefault();

    setMessage("");
    setIsExistingUser(false);
    setIsSuccess(false);

    if (password !== confirmPassword) {
      setMessage("Passwords do not match.");
      return;
    }

    try {
      setLoading(true);

      await axios.post("http://localhost:8000/register", {
        email,
        password,
      });

      setIsSuccess(true);
      setMessage("Account created successfully! Redirecting to login...");

      setTimeout(() => {
        navigate("/login");
      }, 1500);

    } catch (error) {
      const errorMessage =
        error.response?.data?.detail || "Registration failed. Please try again.";

      setMessage(
        Array.isArray(errorMessage)
          ? errorMessage.map((item) => item.msg).join(", ")
          : errorMessage
      );

      const normalizedMessage = String(errorMessage).toLowerCase();

      if (
        normalizedMessage.includes("already exists") ||
        normalizedMessage.includes("already registered")
      ) {
        setIsExistingUser(true);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="register-page">
      <div className="register-card">

        {/* Left welcome panel */}
        <div className="register-welcome">
          <div className="register-brand">
            <div className="register-brand-icon">M</div>
            <span>Market Research AI</span>
          </div>

          <div className="register-welcome-content">
            <span className="register-tag">YOUR RESEARCH JOURNEY STARTS HERE</span>

            <h1>
              Make smarter
              <br />
              <span>market decisions.</span>
            </h1>

            <p>
              Create your account and explore intelligent stock research,
              technical indicators, and market insights in one place.
            </p>

            <div className="register-feature-list">
              <div className="register-feature">
                <span className="feature-check">✓</span>
                AI-powered stock research
              </div>

              <div className="register-feature">
                <span className="feature-check">✓</span>
                Technical market analysis
              </div>

              <div className="register-feature">
                <span className="feature-check">✓</span>
                Your personal research workspace
              </div>
            </div>

            <div className="register-visual">
              <div className="register-visual-top">
                <span>MARKET RESEARCH WORKSPACE</span>
                <span className="register-live">● READY</span>
              </div>

              <div className="register-visual-content">
                <div className="visual-circle">M</div>
                <div>
                  <strong>Your insights begin here.</strong>
                  <p>Research · Analyze · Understand</p>
                </div>
              </div>
            </div>
          </div>

          <p className="register-welcome-footer">
            Intelligent research. Clearer insights.
          </p>
        </div>

        {/* Registration form */}
        <div className="register-form-section">
          <div className="register-form-content">

            <div className="register-mobile-brand">
              <div className="register-brand-icon">M</div>
              <span>Market Research AI</span>
            </div>

            <span className="register-eyebrow">GET STARTED</span>

            <h2>Create your account</h2>

            <p className="register-description">
              Join us and start exploring smarter market research.
            </p>

            <form onSubmit={handleRegister}>

              <div className="register-field">
                <label htmlFor="register-email">Email address</label>

                <input
                  id="register-email"
                  type="email"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  autoComplete="email"
                  required
                />
              </div>

              <div className="register-field">
                <label htmlFor="register-password">Password</label>

                <div className="register-password-wrapper">
                  <input
                    id="register-password"
                    type={showPassword ? "text" : "password"}
                    placeholder="Create a password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete="new-password"
                    required
                  />

                  <button
                    type="button"
                    className="register-toggle"
                    onClick={() => setShowPassword(!showPassword)}
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>

                {password && (
                  <div className="password-strength">
                    <div className="strength-header">
                      <span>Password strength</span>
                      <strong className={`strength-label strength-${strength}`}>
                        {strengthLabels[strength]}
                      </strong>
                    </div>

                    <div className="strength-bars">
                      {[1, 2, 3, 4].map((level) => (
                        <span
                          key={level}
                          className={
                            level <= strength
                              ? `strength-active strength-color-${strength}`
                              : ""
                          }
                        />
                      ))}
                    </div>

                    <div className="password-requirements">
                      <span className={passwordChecks[0] ? "requirement-met" : ""}>
                        {passwordChecks[0] ? "✓" : "○"} 8 characters
                      </span>

                      <span className={passwordChecks[1] ? "requirement-met" : ""}>
                        {passwordChecks[1] ? "✓" : "○"} Uppercase letter
                      </span>

                      <span className={passwordChecks[2] ? "requirement-met" : ""}>
                        {passwordChecks[2] ? "✓" : "○"} Number
                      </span>

                      <span className={passwordChecks[3] ? "requirement-met" : ""}>
                        {passwordChecks[3] ? "✓" : "○"} Special character
                      </span>
                    </div>
                  </div>
                )}
              </div>

              <div className="register-field">
                <label htmlFor="confirm-password">Confirm password</label>

                <div className="register-password-wrapper">
                  <input
                    id="confirm-password"
                    type={showConfirmPassword ? "text" : "password"}
                    placeholder="Re-enter your password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    autoComplete="new-password"
                    required
                  />

                  <button
                    type="button"
                    className="register-toggle"
                    onClick={() =>
                      setShowConfirmPassword(!showConfirmPassword)
                    }
                  >
                    {showConfirmPassword ? "Hide" : "Show"}
                  </button>
                </div>

                {confirmPassword && (
                  <p
                    className={
                      password === confirmPassword
                        ? "password-match"
                        : "password-no-match"
                    }
                  >
                    {password === confirmPassword
                      ? "✓ Passwords match"
                      : "✕ Passwords do not match"}
                  </p>
                )}
              </div>

              {message && (
                <div
                  className={`register-message ${
                    isSuccess ? "register-success" : "register-error"
                  }`}
                  role="alert"
                >
                  {message}
                </div>
              )}

              {isExistingUser && (
                <p className="existing-user-link">
                  Already registered? <Link to="/login">Sign in here</Link>
                </p>
              )}

              <button
                type="submit"
                className="register-submit"
                disabled={loading || isSuccess}
              >
                {loading ? (
                  <>
                    <span className="register-spinner" />
                    Creating account...
                  </>
                ) : (
                  <>
                    Create Account <span>→</span>
                  </>
                )}
              </button>
            </form>

            <div className="register-divider">
              <span>ALREADY A MEMBER?</span>
            </div>

            <p className="register-login-prompt">
              Already have an account?{" "}
              <Link to="/login">Login here</Link>
            </p>

            <p className="register-security">
              Your journey into smarter market research starts here.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

export default Register;
