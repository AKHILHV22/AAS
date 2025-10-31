import { useState, useEffect } from 'react'
import './App.css'

function App() {
  const [health, setHealth] = useState(null)

  useEffect(() => {
    checkBackendHealth()
  }, [])

  const checkBackendHealth = async () => {
    try {
      const response = await fetch('/api/health')
      const data = await response.json()
      setHealth(data)
    } catch (error) {
      setHealth({ status: 'ERROR', message: 'Backend not reachable' })
    }
  }

  return (
    <div className="App">
      <header className="app-header">
        <h1>🏢 AAS - Attrition Analysis System</h1>
        <p>Track and analyze employee attrition</p>
      </header>
      
      <main className="app-main">
        <div className="health-status">
          <h2>System Status</h2>
          {health ? (
            <div className={`status ${health.status === 'OK' ? 'ok' : 'error'}`}>
              <strong>Backend:</strong> {health.message}
              <br />
              <small>Timestamp: {health.timestamp}</small>
            </div>
          ) : (
            <div>Checking system status...</div>
          )}
        </div>
        
        <div className="next-steps">
          <h3>Project Setup Complete ✅</h3>
          <ul>
            <li>✅ Backend Node.js/Express server</li>
            <li>✅ Frontend React application</li>
            <li>✅ Development environment</li>
            <li>🔜 Database setup (AAS-2)</li>
            <li>🔜 User authentication (AAS-3)</li>
          </ul>
        </div>
      </main>
    </div>
  )
}

export default App