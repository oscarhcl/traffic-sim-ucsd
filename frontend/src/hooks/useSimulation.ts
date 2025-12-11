import { useCallback } from 'react'
import { api } from '../services/api'
import { useSimulationStore } from '../stores/simulationStore'

export function useSimulation() {
  const { setStatus, dayOfWeek, hour } = useSimulationStore()

  const play = useCallback(
    async (speed?: number) => {
      try {
        console.log('Play called with speed:', speed)
        const result = await api.controlSimulation('play', speed)
        console.log('Play API result:', result)
        setStatus('running')
        console.log('Status set to running')
      } catch (error) {
        console.error('Failed to play simulation:', error)
      }
    },
    [setStatus]
  )

  const pause = useCallback(async () => {
    try {
      await api.controlSimulation('pause')
      setStatus('paused')
    } catch (error) {
      console.error('Failed to pause simulation:', error)
    }
  }, [setStatus])

  const stop = useCallback(async () => {
    try {
      await api.controlSimulation('stop')
      setStatus('stopped')
    } catch (error) {
      console.error('Failed to stop simulation:', error)
    }
  }, [setStatus])

  const reset = useCallback(async () => {
    try {
      await api.controlSimulation('reset')
      setStatus('stopped')
    } catch (error) {
      console.error('Failed to reset simulation:', error)
    }
  }, [setStatus])

  const configure = useCallback(
    async (config: { dayOfWeek?: number; startHour?: number }) => {
      try {
        await api.configureSimulation({
          day_of_week: config.dayOfWeek ?? dayOfWeek,
          start_hour: config.startHour ?? hour,
        })
      } catch (error) {
        console.error('Failed to configure simulation:', error)
      }
    },
    [dayOfWeek, hour]
  )

  return {
    play,
    pause,
    stop,
    reset,
    configure,
  }
}
