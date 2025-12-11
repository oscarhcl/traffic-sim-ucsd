const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

interface ParkingLotsResponse {
  lots: Array<{
    id: string
    name: string
    location: { lat: number; lng: number }
    capacity: number
    available: number
    percent_full: number
    lot_type: string
  }>
}

interface SimulationStatusResponse {
  status: 'stopped' | 'running' | 'paused'
  current_step: number
  speed_multiplier: number
  day_of_week: number
  hour: number
  vehicle_count: number
  simulated_time: string
}

interface VehiclesResponse {
  vehicles: Array<{
    id: string
    lat: number
    lng: number
    speed: number
    heading: number
  }>
}

async function fetchApi<T>(endpoint: string, options?: RequestInit): Promise<T> {
  console.log(`API call: ${options?.method || 'GET'} ${API_URL}${endpoint}`)
  try {
    const response = await fetch(`${API_URL}${endpoint}`, {
      headers: {
        'Content-Type': 'application/json',
      },
      ...options,
    })

    console.log(`API response status: ${response.status}`)

    if (!response.ok) {
      throw new Error(`API error: ${response.status}`)
    }

    const data = await response.json()
    console.log(`API response data:`, data)
    return data
  } catch (error) {
    console.error(`API error for ${endpoint}:`, error)
    throw error
  }
}

export const api = {
  // Health check
  health: () => fetchApi<{ status: string }>('/api/v1/health'),

  // Parking
  getParkingLots: () => fetchApi<ParkingLotsResponse>('/api/v1/parking/lots'),

  // Simulation
  getSimulationStatus: () =>
    fetchApi<SimulationStatusResponse>('/api/v1/simulation/status'),

  controlSimulation: (action: string, speed?: number) =>
    fetchApi<{ status: string; action: string }>('/api/v1/simulation/control', {
      method: 'POST',
      body: JSON.stringify({ action, speed }),
    }),

  configureSimulation: (config: {
    day_of_week: number
    start_hour: number
    traffic_multiplier?: number
  }) =>
    fetchApi<{ status: string }>('/api/v1/simulation/configure', {
      method: 'POST',
      body: JSON.stringify(config),
    }),

  getVehicles: () => fetchApi<VehiclesResponse>('/api/v1/simulation/vehicles'),

  // Network
  getMapConfig: () =>
    fetchApi<{
      center: { lat: number; lng: number }
      zoom: number
      bounds: { north: number; south: number; east: number; west: number }
    }>('/api/v1/network/config'),

  getRoadNetwork: () =>
    fetchApi<{
      type: string
      features: Array<{
        type: string
        geometry: {
          type: string
          coordinates: number[][]
        }
        properties: Record<string, unknown>
      }>
      bounds: { north: number; south: number; east: number; west: number }
    }>('/api/v1/network/roads'),
}
