import { useSimulationStore } from '../../stores/simulationStore'
import { useSimulation } from '../../hooks/useSimulation'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export function ControlPanel() {
  const {
    status,
    speed,
    setSpeed,
    dayOfWeek,
    setDayOfWeek,
    hour,
    setHour,
    simulatedTime,
  } = useSimulationStore()

  const { play, pause, stop, reset, configure } = useSimulation()

  const handlePlayPause = () => {
    console.log('handlePlayPause called, current status:', status, 'speed:', speed)
    if (status === 'running') {
      console.log('Calling pause()')
      pause()
    } else {
      console.log('Calling play() with speed:', speed)
      play(speed)
    }
  }

  const handleDayChange = (day: number) => {
    setDayOfWeek(day)
    configure({ dayOfWeek: day, startHour: hour })
  }

  const handleHourChange = (newHour: number) => {
    setHour(newHour)
    configure({ dayOfWeek, startHour: newHour })
  }

  return (
    <div className="bg-white rounded-lg shadow-lg p-4 w-80">
      <h2 className="text-lg font-semibold mb-4">Simulation Controls</h2>

      {/* Play/Pause/Stop buttons */}
      <div className="flex gap-2 mb-4">
        <button
          onClick={handlePlayPause}
          className={`flex-1 py-2 px-4 rounded font-medium ${
            status === 'running'
              ? 'bg-yellow-500 hover:bg-yellow-600 text-white'
              : 'bg-green-500 hover:bg-green-600 text-white'
          }`}
        >
          {status === 'running' ? 'Pause' : 'Play'}
        </button>
        <button
          onClick={stop}
          className="flex-1 py-2 px-4 rounded bg-red-500 hover:bg-red-600 text-white font-medium"
        >
          Stop
        </button>
        <button
          onClick={reset}
          className="flex-1 py-2 px-4 rounded bg-gray-500 hover:bg-gray-600 text-white font-medium"
        >
          Reset
        </button>
      </div>

      {/* Speed control */}
      <div className="mb-4">
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Speed: {speed}x
        </label>
        <input
          type="range"
          min="1"
          max="100"
          value={speed}
          onChange={(e) => {
            const newSpeed = Number(e.target.value)
            setSpeed(newSpeed)
            if (status === 'running') {
              play(newSpeed)
            }
          }}
          className="w-full"
        />
        <div className="flex justify-between text-xs text-gray-500">
          <span>1x</span>
          <span>50x</span>
          <span>100x</span>
        </div>
      </div>

      {/* Day of week selector */}
      <div className="mb-4">
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Day of Week
        </label>
        <div className="flex gap-1">
          {DAYS.map((day, index) => (
            <button
              key={day}
              onClick={() => handleDayChange(index)}
              className={`flex-1 py-1 px-1 text-xs rounded ${
                dayOfWeek === index
                  ? 'bg-blue-500 text-white'
                  : 'bg-gray-200 hover:bg-gray-300'
              }`}
            >
              {day}
            </button>
          ))}
        </div>
      </div>

      {/* Hour slider */}
      <div className="mb-4">
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Start Hour: {hour}:00
        </label>
        <input
          type="range"
          min="0"
          max="23"
          value={hour}
          onChange={(e) => handleHourChange(Number(e.target.value))}
          className="w-full"
        />
        <div className="flex justify-between text-xs text-gray-500">
          <span>12 AM</span>
          <span>12 PM</span>
          <span>11 PM</span>
        </div>
      </div>

      {/* Status display */}
      <div className="border-t pt-3">
        <div className="flex justify-between text-sm">
          <span className="text-gray-600">Status:</span>
          <span
            className={`font-medium ${
              status === 'running'
                ? 'text-green-600'
                : status === 'paused'
                ? 'text-yellow-600'
                : 'text-gray-600'
            }`}
          >
            {status.charAt(0).toUpperCase() + status.slice(1)}
          </span>
        </div>
        <div className="flex justify-between text-sm">
          <span className="text-gray-600">Simulated Time:</span>
          <span className="font-mono">{simulatedTime}</span>
        </div>
      </div>
    </div>
  )
}
