
import { useEffect, useState } from 'react'
import Plot from 'react-plotly.js'
import { getTopology } from '../services/api'

const positions = {
  SW1: [0, 0],
  TX_LV: [-2, 0],

  F1: [2, 3],
  E1: [4, 3],

  F2: [2, 1],
  E2: [4, 1],

  F3: [2, -1],
  E3: [4, -1],

  F4: [2, -3],
  E4: [4, -3],
}

function makeLineTrace(lines, color, dash = 'solid') {
  const x = []
  const y = []

  lines.forEach((line) => {
    const from = positions[line.from_bus]
    const to = positions[line.to_bus]

    if (!from || !to) return

    x.push(from[0], to[0], null)
    y.push(from[1], to[1], null)
  })

  return {
    type: 'scatter',
    mode: 'lines',
    x,
    y,
    hoverinfo: 'skip',
    line: {
      color,
      width: 2.5,
      dash,
    },
    showlegend: false,
  }
}

function NetworkTopology() {
  const [topology, setTopology] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    async function loadTopology() {
      try {
        const data = await getTopology()
        setTopology(data)
      } catch (err) {
        setError('Unable to load network topology')
      }
    }

    loadTopology()
  }, [])

  if (error) return <p>{error}</p>
  if (!topology) return <p>Loading network topology...</p>

  const buses = topology.buses || []
  const lines = topology.lines || []
  const trafos = topology.trafos || []

  const mainLines = lines.filter(
    (line) => !line.id.startsWith('TIE')
  )

  const tieLines = lines.filter(
    (line) => line.id.startsWith('TIE')
  )

  const busNames = buses
    .map((bus) => bus.id)
    .filter((id) => positions[id])

  const nodeTrace = {
    type: 'scatter',
    mode: 'markers+text',
    x: busNames.map((id) => positions[id][0]),
    y: busNames.map((id) => positions[id][1]),
    text: busNames,
    textposition: 'top center',
    textfont: {
      size: 11,
      color: '#52645A',
      family: 'DM Sans',
    },
    marker: {
      size: 15,
      color: busNames.map((id) =>
        id === 'SW1' ? '#D6A34D' : '#315C4C'
      ),
      line: {
        color: '#FFFFFF',
        width: 1.5,
      },
    },
    hovertemplate: 'Bus %{text}<extra></extra>',
    showlegend: false,
  }

  const transformerTrace = {
    type: 'scatter',
    mode: 'lines',
    x: [
      positions[trafos[0]?.hv_bus]?.[0] ?? 0,
      positions[trafos[0]?.lv_bus]?.[0] ?? -2,
    ],
    y: [
      positions[trafos[0]?.hv_bus]?.[1] ?? 0,
      positions[trafos[0]?.lv_bus]?.[1] ?? 0,
    ],
    line: {
      color: '#D6A34D',
      width: 2.5,
      dash: 'dot',
    },
    hoverinfo: 'skip',
    showlegend: false,
  }

  return (
    <Plot
      data={[
        makeLineTrace(mainLines, '#82958A'),
        makeLineTrace(tieLines, '#D6A34D', 'dash'),
        transformerTrace,
        nodeTrace,
      ]}
      layout={{
        autosize: true,
        height: 320,
        margin: { l: 25, r: 25, t: 25, b: 25 },
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        xaxis: {
          visible: false,
          fixedrange: true,
        },
        yaxis: {
          visible: false,
          fixedrange: true,
          scaleanchor: 'x',
          scaleratio: 1,
        },
        hoverlabel: {
          bgcolor: '#202C2A',
          font: { color: '#FFFFFF' },
        },
      }}
      config={{
        responsive: true,
        displayModeBar: false,
      }}
      useResizeHandler
      style={{
        width: '100%',
        height: '320px',
      }}
    />
  )
}

export default NetworkTopology
