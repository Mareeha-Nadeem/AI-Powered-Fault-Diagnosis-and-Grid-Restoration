
import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Activity,
  Clock,
  Bot,
  Network,
  ArrowRight,
  Zap,
  X,
  CheckCircle,
} from 'lucide-react'

import { runSimulation, injectFault } from '../services/api'

function FaultMonitoring({ onNavigate }) {
  const [simulation, setSimulation] = useState(null)
  const [error, setError] = useState('')
  const [injecting, setInjecting] = useState(false)
  const [faultResult, setFaultResult] = useState(null)
  const [faultError, setFaultError] = useState('')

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

  async function handleFaultInjection() {
    setInjecting(true)
    setFaultError('')
    setFaultResult(null)

    try {
      const data = await injectFault(
        'feeder_breaker_trip',
        'SW_L3_A'
      )

      setFaultResult(data)
    } catch (err) {
      setFaultError(err.message || 'Fault injection failed')
    } finally {
      setInjecting(false)
    }
  }

  function closeFaultResult() {
    setFaultResult(null)
    setFaultError('')
  }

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

  const faultBuses = faultResult?.unsupplied_buses || []
  const faultLoads = faultResult?.unsupplied_loads || []
  const faultViolations = faultResult?.violations || []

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

        <div style={{ marginTop: '20px' }}>
          <h5>Fault Injection</h5>
          <p>Test a simulated feeder breaker trip.</p>

          <button
            className="details-button"
            type="button"
            onClick={handleFaultInjection}
            disabled={injecting}
          >
            <Zap size={16} />
            {injecting ? 'Injecting Fault...' : 'Inject Feeder Breaker Fault'}
          </button>

          {faultError && (
            <p style={{ color: '#c65b50', marginTop: '12px' }}>
              {faultError}
            </p>
          )}

          {faultResult && (
            <div
              className="panel"
              style={{ marginTop: '16px', padding: '16px' }}
            >
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: '12px',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <CheckCircle size={20} color="#78958a" />
                  <h5 style={{ margin: 0 }}>Fault Injection Result</h5>
                </div>

                <button
                  type="button"
                  onClick={closeFaultResult}
                  aria-label="Close fault result"
                  style={{
                    background: 'transparent',
                    border: 'none',
                    cursor: 'pointer',
                    color: 'inherit',
                    padding: '5px',
                  }}
                >
                  <X size={19} />
                </button>
              </div>

              <p style={{ marginTop: '12px' }}>
                Feeder breaker fault simulation response received.
              </p>

              <div className="fault-details" style={{ marginTop: '12px' }}>
                <div>
                  <span>Fault Type</span>
                  <strong>Feeder Breaker Trip</strong>
                </div>

                <div>
                  <span>Simulation Status</span>
                  <strong>
                    {faultResult.converged ? 'Completed' : 'Not converged'}
                  </strong>
                </div>

                <div>
                  <span>Unsupplied Buses</span>
                  <strong>{faultBuses.join(', ') || 'None'}</strong>
                </div>

                <div>
                  <span>Unsupplied Loads</span>
                  <strong>{faultLoads.join(', ') || 'None'}</strong>
                </div>

                <div>
                  <span>Violations</span>
                  <strong>{faultViolations.length}</strong>
                </div>
              </div>

              <button
                className="details-button"
                type="button"
                onClick={closeFaultResult}
                style={{ marginTop: '16px' }}
              >
                <X size={16} />
                Close Result
              </button>
            </div>
          )}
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
