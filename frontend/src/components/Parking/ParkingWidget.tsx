import { useSimulationStore } from '../../stores/simulationStore'

function getStatusColor(percentFull: number): string {
  if (percentFull < 50) return 'bg-green-500'
  if (percentFull < 80) return 'bg-yellow-500'
  return 'bg-red-500'
}

function getStatusText(percentFull: number): string {
  if (percentFull < 50) return 'Available'
  if (percentFull < 80) return 'Moderate'
  return 'Full'
}

export function ParkingWidget() {
  const parkingLots = useSimulationStore((state) => state.parkingLots)
  const status = useSimulationStore((state) => state.status)
  const setSelectedLotId = useSimulationStore((state) => state.setSelectedLotId)

  // Sort lots by percent full (descending) to show fullest lots first
  const sortedLots = [...parkingLots].sort((a, b) => b.percentFull - a.percentFull)

  // Calculate totals
  const totalCapacity = parkingLots.reduce((sum, lot) => sum + lot.capacity, 0)
  const totalAvailable = parkingLots.reduce((sum, lot) => sum + lot.available, 0)
  const totalPercentFull = totalCapacity > 0 ? ((totalCapacity - totalAvailable) / totalCapacity) * 100 : 0

  return (
    <div className="bg-white rounded-lg shadow-lg p-4 w-72 max-h-[500px] overflow-y-auto">
      <h2 className="text-lg font-semibold mb-2">Parking Availability</h2>

      {/* Simulation status indicator */}
      {status === 'running' && (
        <div className="flex items-center gap-2 mb-2 text-xs text-green-600">
          <span className="w-2 h-2 rounded-full bg-green-500 animate-pulse" />
          <span>Live simulation data</span>
        </div>
      )}

      {/* Overall summary */}
      <div className="bg-gray-50 rounded p-2 mb-3">
        <div className="flex justify-between items-center">
          <span className="text-sm font-medium">Campus Total</span>
          <span className={`px-2 py-0.5 rounded text-white text-xs ${getStatusColor(totalPercentFull)}`}>
            {totalPercentFull.toFixed(0)}% full
          </span>
        </div>
        <p className="text-xs text-gray-500 mt-1">
          {totalAvailable.toLocaleString()} / {totalCapacity.toLocaleString()} spaces available
        </p>
        <div className="mt-2 h-2 bg-gray-200 rounded overflow-hidden">
          <div
            className={`h-full ${getStatusColor(totalPercentFull)} transition-all duration-500`}
            style={{ width: `${totalPercentFull}%` }}
          />
        </div>
      </div>

      {/* Legend */}
      <div className="flex gap-4 mb-3 text-xs">
        <div className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-green-500" />
          <span>&lt;50%</span>
        </div>
        <div className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-yellow-500" />
          <span>50-80%</span>
        </div>
        <div className="flex items-center gap-1">
          <span className="w-3 h-3 rounded-full bg-red-500" />
          <span>&gt;80%</span>
        </div>
      </div>

      {/* Parking lot list */}
      <div className="space-y-2">
        {sortedLots.map((lot) => (
          <div
            key={lot.id}
            className="border rounded p-2 hover:bg-gray-50 cursor-pointer"
            onClick={() => setSelectedLotId(lot.id)}
          >
            <div className="flex justify-between items-start">
              <div className="flex-1">
                <p className="font-medium text-sm">{lot.name}</p>
                <p className="text-xs text-gray-500">
                  {lot.available} / {lot.capacity} spaces
                </p>
              </div>
              <div className="flex flex-col items-end">
                <span
                  className={`px-2 py-0.5 rounded text-white text-xs ${getStatusColor(
                    lot.percentFull
                  )}`}
                >
                  {getStatusText(lot.percentFull)}
                </span>
                <span className="text-xs text-gray-500 mt-1">
                  {lot.percentFull.toFixed(0)}% full
                </span>
              </div>
            </div>
            {/* Progress bar */}
            <div className="mt-2 h-1.5 bg-gray-200 rounded overflow-hidden">
              <div
                className={`h-full ${getStatusColor(lot.percentFull)} transition-all duration-500`}
                style={{ width: `${lot.percentFull}%` }}
              />
            </div>
          </div>
        ))}
      </div>

      {parkingLots.length === 0 && (
        <p className="text-gray-500 text-sm text-center py-4">
          No parking data available
        </p>
      )}
    </div>
  )
}
