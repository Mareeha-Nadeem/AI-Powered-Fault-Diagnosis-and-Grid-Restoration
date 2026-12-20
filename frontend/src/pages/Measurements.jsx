
import { useEffect, useState } from 'react'
import {
  Activity,
  Gauge,
  TrendingUp,
  AlertTriangle,
  Zap,
} from 'lucide-react'
import { runSimulation } from '../services/api'

function Measurements() {
  const [simulation, setSimulation] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    async function loadMeasurements() {
      try {
        const data = await runSimulation()
        setSimulation(data)
      } catch (err) {
        setError('Unable to load electrical measurements')
      }
    }

    loadMeasurements()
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
        <p>Loading electrical measurements...</p>
      </div>
    )
  }

  if (!simulation.converged) {
    return (
      <div className="dashboard-body">
        <h2>Electrical Measurements</h2>
        <p>Simulation did not converge. Measurements are unavailable.</p>
      </div>
    )
  }

  const voltages = Object.values(simulation.bus_vm_pu || {})
  const lineLoadings = Object.values(
    simulation.line_loading_percent || {}
  )
  const transformerLoadings = Object.values(
    simulation.trafo_loading_percent || {}
  )

  const minVoltage = voltages.length
    ? Math.min(...voltages)
    : null

  const maxLineLoading = lineLoadings.length
    ? Math.max(...lineLoadings)
    : null

  const maxTransformerLoading = transformerLoadings.length
    ? Math.max(...transformerLoadings)
    : null

  const unsuppliedLoads = simulation.unsupplied_loads || []

  const getStatus = (value, type) => {
    if (value === null) return 'Unavailable'

    if (type === 'voltage') {
      return value < 0.95 || value > 1.05
        ? 'Warning'
        : 'Normal'
    }

    return value >= 100 ? 'Warning' : 'Normal'
  }

  const measurements = [
    {
      label: 'Minimum Bus Voltage',
      value: minVoltage?.toFixed(3) ?? '—',
      unit: 'pu',
      status: getStatus(minVoltage, 'voltage'),
      icon: Activity,
    },
    {
      label: 'Maximum Line Loading',
      value: maxLineLoading?.toFixed(2) ?? '—',
      unit: '%',
      status: getStatus(maxLineLoading, 'loading'),
      icon: TrendingUp,
    },
    {
      label: 'Transformer Loading',
      value: maxTransformerLoading?.toFixed(2) ?? '—',
      unit: '%',
      status: getStatus(maxTransformerLoading, 'loading'),
      icon: Gauge,
    },
    {
      label: 'Unsupplied Loads',
      value: unsuppliedLoads.length,
      unit: 'loads',
      status: unsuppliedLoads.length > 0 ? 'Warning' : 'Normal',
      icon: Zap,
    },
  ]

  return (
    <div className="dashboard-body">

      <section className="welcome-section">
        <div>
          <div className="eyebrow">NETWORK MONITORING</div>
          <h2>Electrical Measurements</h2>
          <p>Monitor voltage, loading and power flow.</p>
        </div>

        <div className="network-tag">SIMULATION DATA</div>
      </section>

      <section className="stats-grid">
        {measurements.map((item) => (
          <div className="stat-card" key={item.label}>
            <div className="stat-top">
              <span>{item.label}</span>

              <span className="stat-icon">
                <item.icon size={18} />
              </span>
            </div>

            <div className="stat-value">
              {item.value} <small>{item.unit}</small>
            </div>

            <div className="stat-note">{item.status}</div>
          </div>
        ))}
      </section>

      <section className="panel">
        <div className="panel-header">
          <div>
            <h5>Measurement Status</h5>
            <p>Results from the simulated distribution network</p>
          </div>
        </div>

        <div className="fault-content">
          <div className="fault-indicator">
            <AlertTriangle size={19} />
          </div>

          <div>
            <h6>Simulation completed</h6>
            <p>
              Scenario: {simulation.scenario}
              {' · '}
              Converged: Yes
            </p>
          </div>
        </div>

        <div className="fault-details">
          <div>
            <span>Unsupplied Buses</span>
            <strong>
              {simulation.unsupplied_buses?.join(', ') || 'None'}
            </strong>
          </div>

          <div>
            <span>Violations</span>
            <strong>
              {simulation.violations?.length ?? 0}
            </strong>
          </div>
        </div>
      </section>

    </div>
  )
}

export default Measurements
