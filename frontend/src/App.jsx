
import FaultMonitoring from './pages/FaultMonitoring'
import AIAnalysis from './pages/AIAnalysis'
import Restoration from './pages/Restoration'
import Measurements from './pages/Measurements'
import NetworkTopologyPage from './pages/NetworkTopologyPage'
import { useState } from 'react'
import {
  LayoutDashboard,
  Network,
  Activity,
  AlertTriangle,
  Bot,
  RotateCcw,
} from 'lucide-react'

import Overview from './pages/Overview'
import './App.css'

const navigation = [
  { icon: LayoutDashboard, label: 'Overview' },
  { icon: Network, label: 'Network Topology' },
  { icon: Activity, label: 'Measurements' },
  { icon: AlertTriangle, label: 'Fault Monitoring' },
  { icon: Bot, label: 'AI Analysis' },
  { icon: RotateCcw, label: 'Restoration' },
]

function App() {
  const [activePage, setActivePage] = useState('Overview')

  return (
    <div className="app-shell">

      {/* Sidebar */}
      <aside className="sidebar">

        <div className="brand">
          <div className="brand-mark">G</div>
          <div>
            <h5>GridSentinel</h5>
            <span>INTELLIGENT GRID SYSTEMS</span>
          </div>
        </div>

        <div className="nav-heading">WORKSPACE</div>

        <nav className="side-nav">
          {navigation.map((item) => (
            <button
              key={item.label}
              type="button"
              className={`nav-link-custom ${activePage === item.label ? 'active' : ''
                }`}
              onClick={() => setActivePage(item.label)}
            >
              <span className="nav-icon">
                <item.icon size={18} strokeWidth={1.8} />
              </span>

              {item.label}

              {item.label === 'Fault Monitoring' && (
                <span className="nav-count">01</span>
              )}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="system-status">
            <span className="status-dot"></span>
            <div>
              <strong>System operational</strong>
              <small>Simulation environment</small>
            </div>
          </div>

          <div className="sidebar-version">
            GRIDSENTINEL · V1.0
          </div>
        </div>

      </aside>

      {/* Main Content */}
      <main className="main-content">

        {/* Header */}
        <header className="topbar">
          <div>
            <div className="breadcrumb-text">
              WORKSPACE / {activePage.toUpperCase()}
            </div>

            <h4>Distribution Network</h4>
          </div>

          <div className="topbar-right">
            <span className="simulation-badge">
              <span className="status-dot"></span>
              Simulation Active
            </span>

            <div className="user-avatar">GS</div>
          </div>
        </header>

        {/* Page Content */}
        {activePage === 'Overview' && (
          <Overview onNavigate={setActivePage} />
        )}

        {activePage === 'Network Topology' && <NetworkTopologyPage />}

        {activePage === 'Measurements' && <Measurements />}

        {activePage === 'Fault Monitoring' && (
          <FaultMonitoring onNavigate={setActivePage} />
        )}

        {activePage === 'AI Analysis' && <AIAnalysis />}

        {activePage === 'Restoration' && <Restoration />}

      </main>
    </div>
  )
}

export default App
