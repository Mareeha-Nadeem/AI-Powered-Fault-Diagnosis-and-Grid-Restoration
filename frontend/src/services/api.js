const API_BASE_URL = 'http://127.0.0.1:8000'

export async function getHealth() {
  const response = await fetch(`${API_BASE_URL}/health`)

  if (!response.ok) {
    throw new Error('Backend connection failed')
  }

  return response.json()
}

export async function getTopology() {
  const response = await fetch(`${API_BASE_URL}/topology`)

  if (!response.ok) {
    throw new Error('Unable to fetch network topology')
  }

  return response.json()
}



export async function runSimulation() {
  const response = await fetch(`${API_BASE_URL}/simulate`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify({
      scenario: 'line_outage',
      params: {
        element: 'L3',
      },
    }),
  })

  if (!response.ok) {
    throw new Error('Simulation request failed')
  }

  return response.json()
}
