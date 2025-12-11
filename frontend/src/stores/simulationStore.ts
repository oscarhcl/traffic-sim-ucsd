import { create } from 'zustand'

export interface Vehicle {
  id: string
  lat: number
  lng: number
  speed: number
  heading: number
}

export interface ParkingLot {
  id: string
  name: string
  location: { lat: number; lng: number }
  capacity: number
  available: number
  percentFull: number
  lotType: string
}

interface SimulationState {
  // Connection
  isConnected: boolean
  setConnected: (connected: boolean) => void

  // Simulation status
  status: 'stopped' | 'running' | 'paused'
  setStatus: (status: 'stopped' | 'running' | 'paused') => void

  // Time controls
  speed: number
  setSpeed: (speed: number) => void
  dayOfWeek: number
  setDayOfWeek: (day: number) => void
  hour: number
  setHour: (hour: number) => void
  simulatedTime: string
  setSimulatedTime: (time: string) => void

  // Vehicles
  vehicles: Vehicle[]
  setVehicles: (vehicles: Vehicle[]) => void

  // Parking
  parkingLots: ParkingLot[]
  setParkingLots: (lots: ParkingLot[]) => void
  selectedLotId: string | null
  setSelectedLotId: (lotId: string | null) => void
}

export const useSimulationStore = create<SimulationState>((set) => ({
  // Connection
  isConnected: false,
  setConnected: (connected) => set({ isConnected: connected }),

  // Simulation status
  status: 'stopped',
  setStatus: (status) => set({ status }),

  // Time controls
  speed: 1,
  setSpeed: (speed) => set({ speed }),
  dayOfWeek: 0,
  setDayOfWeek: (dayOfWeek) => set({ dayOfWeek }),
  hour: 8,
  setHour: (hour) => set({ hour }),
  simulatedTime: '08:00:00',
  setSimulatedTime: (simulatedTime) => set({ simulatedTime }),

  // Vehicles
  vehicles: [],
  setVehicles: (vehicles) => set({ vehicles }),

  // Parking
  parkingLots: [],
  setParkingLots: (parkingLots) => set({ parkingLots }),
  selectedLotId: null,
  setSelectedLotId: (selectedLotId) => set({ selectedLotId }),
}))
