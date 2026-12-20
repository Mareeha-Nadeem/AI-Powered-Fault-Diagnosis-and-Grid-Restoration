
import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Activity,
  Clock,
  Bot,
  Network,
  ArrowRight,
} from 'lucide-react'
import { runSimulation } from '../services/api'

function FaultMonitoring({ onNavigate }) {
  const [simulation, setSimulation] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    async function loadFaultData() {
      try {
        const data = await runSimulation()
        setSimulation(data)
      } catch (err) {
        setError('Unable to load simulation results')
      }
    }

    loadFaultData()
  }, [])

  if (error) {
    return (
      <div className="dashboard-body">
        <p>{error}</p>
      </div>
    )
  }

  if (!simulation) {
    return (
      <div className="dashboard-body">
        <p>Loading fault information...</p>
      </div>
    )
  }

  const unsuppliedBuses = simulation.unsupplied_buses || []
  const unsuppliedLoads = simulation.unsupplied_loads || []
  const violations = simulation.violations || []

  return (
    <div className="dashboard-body">

      <section className="welcome-section">
        <div>
          <div className="eyebrow">NETWORK MONITORING</div>
          <h2>Fault Monitoring</h2>
          <p>
            Review simulated network outages and their impact.
          </p>
        </div>

        <div className="network-tag">SIMULATION RESULTS</div>
      </section>

      <section className="panel">

        <div className="panel-header">
          <div>
            <h5>Simulation Event</h5>
            <p>Results from the distribution network simulation</p>
          </div>

          <span className="alert-count">
            {unsuppliedBuses.length > 0 ? '01 EVENT' : 'NO EVENT'}
          </span>
        </div>

        <div className="fault-content">
          <div className="fault-indicator">
            <AlertTriangle size={20} />
          </div>

          <div>
            <span className="fault-label">
              {simulation.converged
                ? 'SIMULATION COMPLETED'
                : 'SIMULATION NOT CONVERGED'}
            </span>

            <h6>Line Outage Scenario</h6>

            <p>
              Line L3 · {unsuppliedBuses.length} unsupplied buses
            </p>
          </div>
        </div>

        <div className="fault-details">
          <div>
            <span>Scenario</span>
            <strong>{simulation.scenario}</strong>
          </div>

          <div>
            <span>Simulation Status</span>
            <strong className="status-pending">
              {simulation.converged ? 'Completed' : 'Not converged'}
            </strong>
          </div>

          <div>
            <span>Unsupplied Buses</span>
            <strong>
              {unsuppliedBuses.join(', ') || 'None'}
            </strong>
          </div>

          <div>
            <span>Unsupplied Loads</span>
            <strong>
              {unsuppliedLoads.join(', ') || 'None'}
            </strong>
          </div>

          <div>
            <span>Violations</span>
            <strong>{violations.length}</strong>
          </div>
        </div>

        <div style={{ display: 'grid', gap: '10px', marginTop: '18px' }}>
          <button
            className="details-button"
            type="button"
            onClick={() => onNavigate('AI Analysis')}
          >
            <Bot size={16} />
            View AI Diagnosis
            <ArrowRight size={15} />
          </button>

          <button
            className="details-button"
            type="button"
            onClick={() => onNavigate('Network Topology')}
          >
            <Network size={16} />
            View Network Topology
            <ArrowRight size={15} />
          </button>
        </div>

      </section>

      <section className="stats-grid">

        <div className="stat-card">
          <Activity size={20} />
          <h3>Simulation</h3>
          <p>
            {simulation.converged
              ? 'Power flow converged'
              : 'Power flow did not converge'}
          </p>
        </div>

        <div className="stat-card">
          <Clock size={20} />
          <h3>AI Review</h3>
          <p>Awaiting AI agent integration</p>
        </div>

      </section>

    </div>
  )
}

export default FaultMonitoring
