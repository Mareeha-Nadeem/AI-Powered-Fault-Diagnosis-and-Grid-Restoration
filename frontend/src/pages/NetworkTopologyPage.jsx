
import NetworkTopology from '../components/NetworkTopology'

function NetworkTopologyPage() {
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
          IEEE 33-BUS SYSTEM
        </div>
      </section>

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
            <strong>33</strong>
          </div>

          <div>
            <span>Main Feeder Lines</span>
            <strong>32</strong>
          </div>

          <div>
            <span>Tie Lines</span>
            <strong>05</strong>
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
