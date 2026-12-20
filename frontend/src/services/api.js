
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

export async function runSimulation(scenario = 'line_outage') {
  const response = await fetch(`${API_BASE_URL}/simulate`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify({
      scenario,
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

export async function getScenarios() {
  const response = await fetch(`${API_BASE_URL}/scenarios`)

  if (!response.ok) {
    throw new Error('Unable to fetch scenarios')
  }

  return response.json()
}

export async function injectFault(faultType, elementId) {
  const response = await fetch(`${API_BASE_URL}/inject-fault`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify({
      fault_type: faultType,
      element_id: elementId,
    }),
  })

  if (!response.ok) {
    throw new Error('Fault injection request failed')
  }

  return response.json()
}
