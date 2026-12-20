
import { RotateCcw, ShieldCheck, CheckCircle2 } from 'lucide-react'

function Restoration() {
  return (
    <div className="dashboard-body">
      <section className="welcome-section">
        <div>
          <div className="eyebrow">GRID RECOVERY</div>
          <h2>Network Restoration</h2>
          <p>Review and approve simulated restoration proposals.</p>
        </div>
        <div className="network-tag">SIMULATION ONLY</div>
      </section>

      <section className="panel">
        <div className="panel-header">
          <div>
            <h5>Restoration Proposal</h5>
            <p>Illustrative workflow · No live proposal received</p>
          </div>
          <RotateCcw size={21} />
        </div>

        <div className="fault-content">
          <div className="fault-indicator">
            <ShieldCheck size={20} />
          </div>
          <div>
            <h6>Awaiting restoration plan</h6>
            <p>AI agents and simulation backend are not connected yet.</p>
          </div>
        </div>

        <div className="fault-details">
          <div>
            <span>Validation</span>
            <strong>Pending</strong>
          </div>
          <div>
            <span>Approval</span>
            <strong>Not requested</strong>
          </div>
        </div>

        <p>
          <CheckCircle2 size={15} /> Human approval will be required
          before simulated restoration.
        </p>
      </section>
    </div>
  )
}

export default Restoration
