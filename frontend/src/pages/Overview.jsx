
import { useEffect, useState } from 'react'
import NetworkTopology from '../components/NetworkTopology'
import { getTopology, runSimulation } from '../services/api'
import {
  Network,
  AlertTriangle,
  Bot,
  CheckCircle2,
  ArrowRight,
} from 'lucide-react'

function Overview({ onNavigate }) {
  const [topology, setTopology] = useState(null)
  const [simulation, setSimulation] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    async function loadDashboard() {
      try {
        const [topologyData, simulationData] = await Promise.all([
          getTopology(),
          runSimulation(),
        ])

        setTopology(topologyData)
        setSimulation(simulationData)
      } catch (err) {
        setError(err.message || 'Unable to load dashboard data')
      }
    }

    loadDashboard()
  }, [])

  const totalBuses = topology?.buses?.length ?? 0
  const unsuppliedBuses = simulation?.unsupplied_buses || []

  const activeFaults = simulation
    ? (unsuppliedBuses.length > 0 ? 1 : 0)
    : '—'

  const healthyBuses = simulation?.converged
    ? totalBuses - unsuppliedBuses.length
    : '—'

  const stats = [
    {
      label: 'Total Buses',
      value: topology ? totalBuses : '—',
      note: 'Network nodes',
      icon: Network,
    },
    {
      label: 'Active Faults',
      value: activeFaults,
      note: 'Simulation result',
      icon: AlertTriangle,
      alert: true,
    },
    {
      label: 'Supplied Buses',
      value: healthyBuses,
      note: 'Receiving supply',
      icon: CheckCircle2,
      good: true,
    },
    {
      label: 'AI Agents',
      value: '04',
      note: 'Awaiting integration',
      icon: Bot,
    },
  ]

  return (
    <div className="dashboard-body">

      <section className="welcome-section">
        <div>
          <div className="eyebrow">NETWORK CONTROL CENTER</div>
          <h2>Grid Overview</h2>
          <p>
            Monitor network conditions, detect faults and
            review restoration activity.
          </p>
        </div>

        <div className="network-tag">
          10-BUS SIMULATED GRID
        </div>
      </section>

      {error && (
        <p className="error-message">
          {error}
        </p>
      )}

      <section className="stats-grid">
        {stats.map((stat) => (
          <div className="stat-card" key={stat.label}>
            <div className="stat-top">
              <span>{stat.label}</span>
              <span
                className={`stat-icon ${stat.alert ? 'red' : ''} ${stat.good ? 'green' : ''}`}
              >
                <stat.icon size={17} />
              </span>
            </div>

            <div className="stat-value">{stat.value}</div>
            <div className="stat-note">{stat.note}</div>
          </div>
        ))}
      </section>

      <section className="content-grid">

        <div className="network-placeholder">
          <NetworkTopology />
        </div>

        <div className="panel fault-panel">

          <div className="panel-header">
            <div>
              <h5>Fault Monitoring</h5>
              <p>Latest simulation results</p>
            </div>

            <span className="alert-count">
              {simulation
                ? `${activeFaults} ALERT`
                : 'LOADING'}
            </span>
          </div>

          <div className="fault-content">
            <div className="fault-indicator">
              <AlertTriangle size={19} />
            </div>

            <div>
              <span className="fault-label">
                {simulation?.converged
                  ? 'SIMULATION RESULT'
                  : 'WAITING FOR DATA'}
              </span>

              <h6>
                {simulation
                  ? 'Line Outage'
                  : 'Loading simulation...'}
              </h6>

              <p>
                {simulation
                  ? `Line L3 · Affected: ${unsuppliedBuses.join(', ') || 'None'}`
                  : 'Connecting to backend'}
              </p>
            </div>
          </div>

          <div className="fault-details">
            <div>
              <span>Scenario</span>
              <strong>
                {simulation?.scenario || '—'}
              </strong>
            </div>

            <div>
              <span>Status</span>
              <strong className="status-pending">
                {simulation
                  ? simulation.converged
                    ? 'Simulation complete'
                    : 'Not converged'
                  : 'Pending'}
              </strong>
            </div>
          </div>

          <button
            className="details-button"
            type="button"
            onClick={() => onNavigate('Fault Monitoring')}
          >
            View fault details
            <ArrowRight size={15} />
          </button>

        </div>
      </section>

      <section className="panel bottom-panel">
        <div>
          <h5>AI Agent Activity</h5>
          <p>Intelligent analysis and restoration workflow</p>
        </div>

        <div className="agent-grid">
          {[
            'Diagnosis',
            'Impact Analysis',
            'Restoration Planning',
            'Safety Review',
          ].map((agent, index) => (
            <div className="agent-item" key={agent}>
              <span className="agent-number">
                0{index + 1}
              </span>

              <div>
                <strong>{agent}</strong>
                <small>Awaiting backend integration</small>
              </div>

              <span className="agent-status">Pending</span>
            </div>
          ))}
        </div>
      </section>

      <footer className="dashboard-footer">
        <span>
          GridSentinel · AI-Powered Grid Restoration
        </span>
        <span>
          Simulation only · Not connected to a physical grid
        </span>
      </footer>

    </div>
  )
}

export default Overview
