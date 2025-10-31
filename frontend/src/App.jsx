import React from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import Login from './components/Login';
import AuthService from './services/auth';
import './App.css';

// Protected Route component
const ProtectedRoute = ({ children }) => {
  return AuthService.isAuthenticated() ? children : <Navigate to="/login" />;
};

// Public Route component (redirect to dashboard if already authenticated)
const PublicRoute = ({ children }) => {
  return !AuthService.isAuthenticated() ? children : <Navigate to="/dashboard" />;
};

function App() {
  return (
    <Router>
      <div className="App">
        <Routes>
          {/* Public routes */}
          <Route 
            path="/login" 
            element={
              <PublicRoute>
                <Login />
              </PublicRoute>
            } 
          />
          
          {/* Protected routes */}
          <Route 
            path="/dashboard" 
            element={
              <ProtectedRoute>
                <Dashboard />
              </ProtectedRoute>
            } 
          />
          
          {/* Default route */}
          <Route path="/" element={<Navigate to="/dashboard" />} />
          
          {/* 404 route */}
          <Route path="*" element={<NotFound />} />
        </Routes>
      </div>
    </Router>
  );
}

// Temporary components (will be implemented in later stories)
function Dashboard() {
  const user = AuthService.getCurrentUser();
  
  const handleLogout = async () => {
    await AuthService.logout();
    window.location.reload();
  };

  return (
    <div className="dashboard">
      <header className="dashboard-header">
        <h1>🏢 AAS Dashboard</h1>
        <div className="user-info">
          <span>Welcome, {user?.username} ({user?.role})</span>
          <button onClick={handleLogout} className="logout-btn">
            Logout
          </button>
        </div>
      </header>
      <main>
        <div className="welcome-message">
          <h2>Authentication Successful! ✅</h2>
          <p>User: {user?.username}</p>
          <p>Role: {user?.role}</p>
          <p>JWT token is working correctly.</p>
          <div className="next-features">
            <h3>Next Features to Implement:</h3>
            <ul>
              <li>🔜 Password hashing & security (AAS-4)</li>
              <li>🔜 RBAC enforcement (AAS-5)</li>
              <li>🔜 Data management module</li>
              <li>🔜 Analytics dashboard</li>
            </ul>
          </div>
        </div>
      </main>
    </div>
  );
}

function NotFound() {
  return (
    <div className="not-found">
      <h1>404 - Page Not Found</h1>
      <p>The page you're looking for doesn't exist.</p>
      <a href="/">Go to Dashboard</a>
    </div>
  );
}

export default App;