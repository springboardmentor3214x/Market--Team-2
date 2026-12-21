
import { BrowserRouter, Routes, Route, Link } from "react-router-dom";

import Register from "./pages/Register";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";

import Watchlist from "./pages/Watchlist";
import Preferences from "./pages/Preferences";
import ResearchHistory from "./pages/ResearchHistory";

import StockResearch from "./pages/StockResearch";

import ProtectedRoute from "./components/ProtectedRoute";
import TechnicalAnalysis from "./pages/TechnicalAnalysis";
import NewsAnalysis from "./pages/NewsAnalysis";
import FundamentalAnalysis from "./pages/FundamentalAnalysis";
import RiskAnalysis from "./pages/RiskAnalysis";
import SupervisorResearch from "./pages/SupervisorResearch";
import ResearchReports from "./pages/ResearchReports";

function NotFound() {
  return (
    <div style={{ textAlign: "center", marginTop: "100px" }}>
      <h1>404 - Page Not Found</h1>
      <p>The page you are looking for does not exist.</p>
      <Link to="/dashboard">Go to Dashboard</Link>
    </div>
  );
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* Authentication Routes */}
        <Route path="/" element={<Register />} />
        <Route path="/register" element={<Register />} />
        <Route path="/login" element={<Login />} />

        {/* Dashboard */}
        <Route
          path="/dashboard"
          element={
            <ProtectedRoute>
              <Dashboard />
            </ProtectedRoute>
          }
        />

        {/* Module 1 Routes */}
        <Route
          path="/watchlist"
          element={
            <ProtectedRoute>
              <Watchlist />
            </ProtectedRoute>
          }
        />

        <Route
          path="/preferences"
          element={
            <ProtectedRoute>
              <Preferences />
            </ProtectedRoute>
          }
        />

        <Route
          path="/research-history"
          element={
            <ProtectedRoute>
              <ResearchHistory />
            </ProtectedRoute>
          }
        />

        {/* Module 2 Route */}
        <Route
          path="/stock-research"
          element={
            <ProtectedRoute>
              <StockResearch />
            </ProtectedRoute>
          }
        />
        {/* Module 4 Route */}
        <Route
          path="/technical-analysis"
          element={
            <ProtectedRoute>
              <TechnicalAnalysis />
            </ProtectedRoute>
          }
        />

        {/* Module 5 Route */}
        <Route
          path="/news-analysis"
          element={
            <ProtectedRoute>
              <NewsAnalysis />
            </ProtectedRoute>
          }
        />

        {/* Module 3 Fundamental & Risk Routes */}
        <Route
          path="/fundamental-analysis"
          element={
            <ProtectedRoute>
              <FundamentalAnalysis />
            </ProtectedRoute>
          }
        />
        <Route
          path="/risk-analysis"
          element={
            <ProtectedRoute>
              <RiskAnalysis />
            </ProtectedRoute>
          }
        />

        {/* Module 7 Route - Supervisor Multi-Agent Orchestration */}
        <Route
          path="/supervisor-research"
          element={
            <ProtectedRoute>
              <SupervisorResearch />
            </ProtectedRoute>
          }
        />

        {/* Module 8 Route - AI-Powered Research Reports */}
        <Route
          path="/reports"
          element={
            <ProtectedRoute>
              <ResearchReports />
            </ProtectedRoute>
          }
        />


        {/* 404 Route */}
        <Route path="*" element={<NotFound />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
