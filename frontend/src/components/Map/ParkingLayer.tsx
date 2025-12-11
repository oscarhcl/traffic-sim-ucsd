import { useEffect, useRef } from 'react'
import { useMap } from 'react-leaflet'
import L from 'leaflet'
import { useSimulationStore } from '../../stores/simulationStore'

// Create a square icon for parking lots
function createParkingIcon(percentFull: number): L.DivIcon {
  // Color based on availability
  let bgColor = '#3b82f6' // Blue base
  let borderColor = '#1d4ed8'

  if (percentFull >= 80) {
    bgColor = '#1e40af' // Darker blue when almost full
    borderColor = '#1e3a8a'
  } else if (percentFull >= 50) {
    bgColor = '#2563eb' // Medium blue
    borderColor = '#1d4ed8'
  }

  return L.divIcon({
    className: 'parking-marker',
    html: `
      <div style="
        width: 20px;
        height: 20px;
        background-color: ${bgColor};
        border: 3px solid ${borderColor};
        border-radius: 3px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.3);
        display: flex;
        align-items: center;
        justify-content: center;
        color: white;
        font-weight: bold;
        font-size: 10px;
      ">P</div>
    `,
    iconSize: [20, 20],
    iconAnchor: [10, 10],
    popupAnchor: [0, -12],
  })
}

export function ParkingLayer() {
  const map = useMap()
  // Subscribe to store directly inside the MapContainer child
  const lots = useSimulationStore((state) => state.parkingLots)
  const markersRef = useRef<Map<string, L.Marker>>(new Map())
  const paneCreated = useRef(false)

  // Create custom pane for parking markers (above roads, below vehicles)
  useEffect(() => {
    if (!paneCreated.current && !map.getPane('parkingPane')) {
      map.createPane('parkingPane')
      const pane = map.getPane('parkingPane')
      if (pane) {
        pane.style.zIndex = '600'
      }
      paneCreated.current = true
      console.log('Created parkingPane')
    }
  }, [map])

  useEffect(() => {
    console.log(`ParkingLayer: Processing ${lots.length} parking lots`)

    const currentMarkers = markersRef.current
    const lotIds = new Set(lots.map((l) => l.id))

    // Remove markers for lots that no longer exist
    for (const [id, marker] of currentMarkers) {
      if (!lotIds.has(id)) {
        map.removeLayer(marker)
        currentMarkers.delete(id)
      }
    }

    // Update or create markers for current lots
    for (const lot of lots) {
      const existingMarker = currentMarkers.get(lot.id)

      if (existingMarker) {
        // Update existing marker icon (in case availability changed)
        existingMarker.setIcon(createParkingIcon(lot.percentFull))
      } else {
        // Create new marker - add directly to map like VehicleLayer does
        const icon = createParkingIcon(lot.percentFull)
        const marker = L.marker([lot.location.lat, lot.location.lng], {
          icon,
          pane: 'parkingPane',
        })

        // Availability color for popup
        let availColor = '#22c55e' // Green
        if (lot.percentFull >= 80) availColor = '#ef4444' // Red
        else if (lot.percentFull >= 50) availColor = '#eab308' // Yellow

        const lotTypeLabel = lot.lotType === 'S' ? 'Student' : lot.lotType === 'V' ? 'Visitor' : lot.lotType

        marker.bindPopup(`
          <div style="padding: 8px; min-width: 150px;">
            <strong style="font-size: 14px;">🅿️ ${lot.name}</strong><br/>
            <span style="color: ${availColor}; font-weight: bold;">
              ${lot.available} available
            </span> / ${lot.capacity} total<br/>
            <span style="color: ${lot.percentFull > 80 ? '#ef4444' : '#666'};">
              ${lot.percentFull.toFixed(0)}% full
            </span><br/>
            <span style="color: #888; font-size: 11px;">
              Type: ${lotTypeLabel}
            </span>
          </div>
        `)

        marker.bindTooltip(lot.name, { direction: 'top', offset: [0, -12] })

        // Add directly to map (same pattern as VehicleLayer)
        marker.addTo(map)
        currentMarkers.set(lot.id, marker)
      }
    }

    console.log(`ParkingLayer: Rendered ${lots.length} parking lots on map`)
  }, [lots, map])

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
