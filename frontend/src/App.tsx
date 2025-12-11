import { useEffect, useRef } from 'react'
import { Map } from './components/Map/Map'
import { ControlPanel } from './components/Controls/ControlPanel'
import { ParkingWidget } from './components/Parking/ParkingWidget'
import { useSimulationStore } from './stores/simulationStore'
import { api } from './services/api'

function App() {
  const { status, setVehicles, setSimulatedTime, setParkingLots } =
    useSimulationStore()
  const initialized = useRef(false)

  // Initialize on mount (only once, avoid React Strict Mode double-mount)
  useEffect(() => {
    if (initialized.current) return
    initialized.current = true

    const init = async () => {
      try {
        console.log('Initializing app...')
        // Stop any running simulation
        await api.controlSimulation('stop')
        console.log('Stopped simulation')
        useSimulationStore.getState().setStatus('stopped')
        setSimulatedTime('08:00:00')

        // Fetch parking lots
        const data = await api.getParkingLots()
        console.log('Got parking lots:', data.lots.length)
        const lots = data.lots.map((lot) => ({
          id: lot.id,
          name: lot.name,
          location: lot.location,
          capacity: lot.capacity,
          available: lot.available,
          percentFull: lot.percent_full,
          lotType: lot.lot_type,
        }))
        setParkingLots(lots)
        console.log('App initialized')
      } catch (error) {
        console.error('Failed to initialize:', error)
      }
    }
    init()
  }, [setSimulatedTime, setParkingLots])

  // Refresh parking lots periodically
  useEffect(() => {
    const fetchParkingLots = async () => {
      try {
        const data = await api.getParkingLots()
        const lots = data.lots.map((lot) => ({
          id: lot.id,
          name: lot.name,
          location: lot.location,
          capacity: lot.capacity,
          available: lot.available,
          percentFull: lot.percent_full,
          lotType: lot.lot_type,
        }))
        setParkingLots(lots)
      } catch (error) {
        console.error('Failed to fetch parking lots:', error)
      }
    }

    // Refresh every 30s when stopped, every 2s when running
    const interval = setInterval(fetchParkingLots, status === 'running' ? 2000 : 30000)
    return () => clearInterval(interval)
  }, [setParkingLots, status])

  // Poll for vehicles when simulation is running
  useEffect(() => {
    if (status !== 'running') return

    const fetchData = async () => {
      try {
        const data = await api.getVehicles()
        setVehicles(data.vehicles)

        const statusData = await api.getSimulationStatus()
        setSimulatedTime(statusData.simulated_time)
      } catch (error) {
        console.error('Failed to fetch vehicles:', error)
      }
    }

    // Fetch immediately when status becomes 'running'
    fetchData()

    // Then poll every 200ms
    const interval = setInterval(fetchData, 200)

    return () => clearInterval(interval)
  }, [status, setVehicles, setSimulatedTime])

  return (
    <div className="h-screen w-screen flex flex-col">
      {/* Header */}
      <header className="bg-gray-900 text-white px-4 py-2 flex items-center justify-between">
        <h1 className="text-xl font-bold">UCSD Traffic Simulation</h1>
        <div className="flex items-center gap-2">
          <span
            className={`w-2 h-2 rounded-full ${
              status === 'running' ? 'bg-green-500' : 'bg-gray-500'
            }`}
          />
          <span className="text-sm text-gray-400">
            {status === 'running' ? 'Running' : status === 'paused' ? 'Paused' : 'Stopped'}
          </span>
        </div>
      </header>

      {/* Main content */}
      <main className="flex-1 relative">
        <Map />

        {/* Control Panel - Bottom Left */}
        <div className="absolute bottom-4 left-4 z-[1000]">
          <ControlPanel />
        </div>

        {/* Parking Widget - Top Right */}
        <div className="absolute top-4 right-4 z-[1000]">
          <ParkingWidget />
        </div>
      </main>
    </div>
  )
}

export default App
