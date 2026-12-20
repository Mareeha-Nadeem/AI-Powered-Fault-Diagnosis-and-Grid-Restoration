
import { useEffect, useState } from 'react'
import NetworkTopology from '../components/NetworkTopology'
import { getTopology } from '../services/api'

function NetworkTopologyPage() {
  const [topology, setTopology] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    async function loadTopology() {
      try {
        const data = await getTopology()
        setTopology(data)
      } catch (err) {
        setError(err.message || 'Unable to load network topology')
      }
    }

    loadTopology()
  }, [])

  const totalBuses = topology?.buses?.length ?? 0

  const lines = topology?.lines || []

  const mainFeederLines = lines.filter(
    (line) => line.id?.startsWith('L')
  ).length

  const tieLines = lines.filter(
    (line) => line.id?.startsWith('TIE')
  ).length

  return (
    <div className="dashboard-body">

      <section className="welcome-section">
        <div>
          <div className="eyebrow">NETWORK CONTROL CENTER</div>
          <h2>Network Topology</h2>
          <p>
            Visual representation of the distribution network
            and connected buses.
          </p>
        </div>

        <div className="network-tag">
          10-BUS SIMULATED GRID
        </div>
      </section>

      {error && (
        <p className="error-message">{error}</p>
      )}

      <section className="panel">
        <div className="panel-header">
          <div>
            <h5>Distribution Network Map</h5>
            <p>Bus connections and feeder structure</p>
          </div>

          <span className="simulation-badge">
            Simulation View
          </span>
        </div>

        <NetworkTopology />

        <div className="fault-details">
          <div>
            <span>Network Buses</span>
            <strong>{topology ? totalBuses : '—'}</strong>
          </div>

          <div>
            <span>Main Feeder Lines</span>
            <strong>{topology ? mainFeederLines : '—'}</strong>
          </div>

          <div>
            <span>Tie Lines</span>
            <strong>{topology ? tieLines : '—'}</strong>
          </div>
        </div>
      </section>

      <footer className="dashboard-footer">
        <span>GridSentinel · Network Topology</span>
        <span>Simulation only · Demo visualization</span>
      </footer>

    </div>
  )
}

export default NetworkTopologyPage
