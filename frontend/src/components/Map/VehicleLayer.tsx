import { useEffect, useRef } from 'react'
import { useMap } from 'react-leaflet'
import L from 'leaflet'
import { useSimulationStore } from '../../stores/simulationStore'

export function VehicleLayer() {
  const map = useMap()
  const vehicles = useSimulationStore((state) => state.vehicles)
  const markersRef = useRef<Map<string, L.CircleMarker>>(new Map())
  const paneCreated = useRef(false)

  useEffect(() => {
    // Create a custom pane for vehicles with high z-index (only once)
    if (!paneCreated.current && !map.getPane('vehiclePane')) {
      map.createPane('vehiclePane')
      const pane = map.getPane('vehiclePane')
      if (pane) {
        pane.style.zIndex = '650' // Above markers (600) and below popups (700)
      }
      paneCreated.current = true
      console.log('Created vehiclePane')
    }
  }, [map])

  useEffect(() => {
    if (vehicles.length > 0) {
      console.log(`VehicleLayer: Updating ${vehicles.length} vehicles, first:`, vehicles[0])
    }

    const currentMarkers = markersRef.current
    const vehicleIds = new Set(vehicles.map((v) => v.id))

    // Remove markers for vehicles that no longer exist
    for (const [id, marker] of currentMarkers) {
      if (!vehicleIds.has(id)) {
        map.removeLayer(marker)
        currentMarkers.delete(id)
      }
    }

    // Update or create markers for current vehicles
    for (const vehicle of vehicles) {
      const existingMarker = currentMarkers.get(vehicle.id)

      if (existingMarker) {
        // Update position smoothly
        existingMarker.setLatLng([vehicle.lat, vehicle.lng])
      } else {
        // Create new marker with custom pane
        const marker = L.circleMarker([vehicle.lat, vehicle.lng], {
          radius: 8,
          fillColor: '#ef4444',
          color: '#7f1d1d',
          weight: 2,
          opacity: 1,
          fillOpacity: 1,
          pane: 'vehiclePane',
        })

        marker.bindTooltip(
          `Vehicle: ${vehicle.id}<br/>Speed: ${vehicle.speed.toFixed(1)} m/s`,
          { direction: 'top' }
        )

        marker.addTo(map)
        currentMarkers.set(vehicle.id, marker)
      }
    }
  }, [vehicles, map])

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      markersRef.current.forEach((marker) => {
        map.removeLayer(marker)
      })
      markersRef.current.clear()
    }
  }, [map])

  return null
}
