
import { useEffect, useState } from 'react'
import NetworkTopology from '../components/NetworkTopology'
import {
  getTopology,
  runSimulation,
  getScenarios,
} from '../services/api'

import {
  Network,
  AlertTriangle,
  Bot,
  CheckCircle2,
  ArrowRight,
  Play,
} from 'lucide-react'

function Overview({ onNavigate }) {
  const [topology, setTopology] = useState(null)
  const [simulation, setSimulation] = useState(null)
  const [scenarios, setScenarios] = useState([])
  const [selectedScenario, setSelectedScenario] = useState('line_outage')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [successMessage, setSuccessMessage] = useState('')

  useEffect(() => {
    async function loadDashboard() {
      try {
        const [topologyData, simulationData, scenarioData] =
          await Promise.all([
            getTopology(),
            runSimulation(),
            getScenarios(),
          ])

        setTopology(topologyData)
        setSimulation(simulationData)
        setScenarios(scenarioData.scenarios || [])
      } catch (err) {
        setError(err.message || 'Unable to load dashboard data')
      }
    }

    loadDashboard()
  }, [])

  async function handleRunSimulation() {
    setLoading(true)
    setError('')
    setSuccessMessage('')

    try {
      const data = await runSimulation(selectedScenario)

      setSimulation(data)
      setSuccessMessage('Simulation completed successfully.')
    } catch (err) {
      setError(err.message || 'Simulation failed')
    } finally {
      setLoading(false)
    }
  }

  const totalBuses = topology?.buses?.length ?? 0
  const unsuppliedBuses = simulation?.unsupplied_buses || []
  const unsuppliedLoads = simulation?.unsupplied_loads || []
  const violations = simulation?.violations || []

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
        <p className="error-message">{error}</p>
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
              {simulation ? `${activeFaults} ALERT` : 'LOADING'}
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
                {simulation?.scenario || 'Loading simulation...'}
              </h6>

              <p>
                {simulation
                  ? `Affected buses: ${unsuppliedBuses.join(', ') || 'None'}`
                  : 'Connecting to backend'}
              </p>
            </div>
          </div>

          <div className="fault-details">
            <div>
              <span>Scenario</span>
              <strong>{simulation?.scenario || '—'}</strong>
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
          <h5>Simulation Scenarios</h5>
          <p>Select a scenario and run the backend simulation.</p>
        </div>

        <div style={{ marginTop: '16px' }}>
          <select
            value={selectedScenario}
            onChange={(e) => setSelectedScenario(e.target.value)}
            disabled={loading || scenarios.length === 0}
            style={{
              width: '100%',
              padding: '12px',
              borderRadius: '8px',
              border: '1px solid #78958a',
              background: 'transparent',
              color: 'inherit',
              marginBottom: '12px',
            }}
          >
            {scenarios.map((scenario) => (
              <option key={scenario} value={scenario}>
                {scenario.replaceAll('_', ' ').toUpperCase()}
              </option>
            ))}
          </select>

          <button
            className="details-button"
            type="button"
            onClick={handleRunSimulation}
            disabled={loading || scenarios.length === 0}
          >
            <Play size={16} />
            {loading ? 'Running Simulation...' : 'Run Simulation'}
          </button>

          {successMessage && (
            <p style={{ color: '#315c4c', marginTop: '12px' }}>
              <CheckCircle2 size={15} style={{ verticalAlign: 'middle' }} />
              {' '}{successMessage}
            </p>
          )}
        </div>
      </section>

      {simulation && (
        <section className="panel bottom-panel">
          <h5>Simulation Result</h5>
          <p>Latest response received from the backend.</p>

          <div className="fault-details" style={{ marginTop: '16px' }}>
            <div>
              <span>Scenario</span>
              <strong>{simulation.scenario || '—'}</strong>
            </div>

            <div>
              <span>Convergence</span>
              <strong>
                {simulation.converged ? 'Successful' : 'Failed'}
              </strong>
            </div>

            <div>
              <span>Unsupplied Buses</span>
              <strong>{unsuppliedBuses.join(', ') || 'None'}</strong>
            </div>

            <div>
              <span>Unsupplied Loads</span>
              <strong>{unsuppliedLoads.join(', ') || 'None'}</strong>
            </div>

            <div>
              <span>Violations</span>
              <strong>{violations.length}</strong>
            </div>
          </div>
        </section>
      )}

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
              <span className="agent-number">0{index + 1}</span>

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
