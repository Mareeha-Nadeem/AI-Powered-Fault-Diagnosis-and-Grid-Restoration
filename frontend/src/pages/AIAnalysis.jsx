
import {
  Bot,
  Search,
  BarChart3,
  ShieldCheck,
  ArrowRight,
} from 'lucide-react'

const agents = [
  {
    name: 'Diagnosis Agent',
    task: 'Identify the possible fault',
    detail: 'Analyses voltage, current and network measurements to identify the fault type and location.',
    output: 'Fault type and location',
    icon: Search,
  },
  {
    name: 'Impact Analysis Agent',
    task: 'Evaluate affected network buses',
    detail: 'Evaluates affected buses, loads and the potential impact of the detected fault.',
    output: 'Affected buses and loads',
    icon: BarChart3,
  },
  {
    name: 'Restoration Planning Agent',
    task: 'Prepare restoration proposal',
    detail: 'Proposes a possible restoration plan while considering network operating conditions.',
    output: 'Proposed restoration plan',
    icon: Bot,
  },
  {
    name: 'Safety Review Agent',
    task: 'Review operational safety constraints',
    detail: 'Reviews the proposed plan against safety and operating constraints.',
    output: 'Safety review result',
    icon: ShieldCheck,
  },
]

function AIAnalysis() {
  return (
    <div className="dashboard-body">
      <section className="welcome-section">
        <div>
          <div className="eyebrow">INTELLIGENT ANALYSIS</div>
          <h2>AI Agent Analysis</h2>
          <p>Four agents collaborate to analyse network faults.</p>
        </div>
        <div className="network-tag">4 AI AGENTS</div>
      </section>

      <section className="panel bottom-panel">
        <div>
          <h5>Agent Workflow</h5>
          <p>Analysis and decision-support stages</p>
        </div>

        <div className="agent-grid">
          {agents.map((agent, index) => (
            <div className="agent-item" key={agent.name}>
              <span className="agent-number">0{index + 1}</span>
              <div>
                <strong>{agent.name}</strong>
                <small>{agent.task}</small>
              </div>
              <span className="agent-status">Pending</span>
            </div>
          ))}
        </div>
      </section>

      <section className="panel">
        <div className="panel-header">
          <div>
            <h5>Agent Responsibilities</h5>
            <p>Expected output from each AI agent</p>
          </div>
        </div>

        <div className="agent-detail-grid">
          {agents.map((agent) => (
            <div className="stat-card" key={agent.name}>
              <div className="stat-top">
                <span>{agent.name}</span>
                <span className="stat-icon">
                  <agent.icon size={18} />
                </span>
              </div>

              <p>{agent.detail}</p>

              <div className="stat-note">
                Expected output: {agent.output}
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="panel">
        <h5>Analysis Status</h5>
        <p>
          Waiting for backend agent responses. No live AI analysis
          is connected yet.
        </p>
      </section>
    </div>
  )
}

export default AIAnalysis
