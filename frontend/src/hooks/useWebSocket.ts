import { useEffect, useRef, useCallback } from 'react'
import { useSimulationStore } from '../stores/simulationStore'

const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8000'

interface VehicleUpdate {
  type: 'vehicle_update'
  timestamp: string
  vehicles: Array<{
    id: string
    lat: number
    lng: number
    speed: number
    heading: number
  }>
}

interface SimulationStateUpdate {
  type: 'simulation_state'
  status: 'running' | 'paused' | 'stopped'
  current_time: string
  speed: number
}

type WSMessage = VehicleUpdate | SimulationStateUpdate

export function useWebSocket() {
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null)
  const { setConnected, setVehicles, setStatus, setSimulatedTime } =
    useSimulationStore()

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      return
    }

    try {
      const ws = new WebSocket(`${WS_URL}/ws/simulation`)

      ws.onopen = () => {
        console.log('WebSocket connected')
        setConnected(true)

        // Subscribe to updates
        ws.send(
          JSON.stringify({
            type: 'subscribe',
            channels: ['vehicles', 'simulation_state'],
          })
        )
      }

      ws.onmessage = (event) => {
        try {
          const message: WSMessage = JSON.parse(event.data)

          switch (message.type) {
            case 'vehicle_update':
              setVehicles(message.vehicles)
              break

            case 'simulation_state':
              setStatus(message.status)
              setSimulatedTime(message.current_time)
              break
          }
        } catch (error) {
          console.error('Failed to parse WebSocket message:', error)
        }
      }

      ws.onclose = () => {
        console.log('WebSocket disconnected')
        setConnected(false)

        // Attempt to reconnect after 3 seconds
        reconnectTimeoutRef.current = setTimeout(() => {
          connect()
        }, 3000)
      }

      ws.onerror = (error) => {
        console.error('WebSocket error:', error)
      }

      wsRef.current = ws
    } catch (error) {
      console.error('Failed to create WebSocket:', error)
    }
  }, [setConnected, setVehicles, setStatus, setSimulatedTime])

  const disconnect = useCallback(() => {
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current)
    }

    if (wsRef.current) {
      wsRef.current.close()
      wsRef.current = null
    }

    setConnected(false)
  }, [setConnected])

  const send = useCallback((message: object) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(message))
    }
  }, [])

  // Auto-connect on mount
  useEffect(() => {
    connect()

    return () => {
      disconnect()
    }
  }, [connect, disconnect])

  return {
    connect,
    disconnect,
    send,
    isConnected: wsRef.current?.readyState === WebSocket.OPEN,
  }
}
