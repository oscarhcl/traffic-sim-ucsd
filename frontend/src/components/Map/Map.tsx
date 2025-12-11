import { useEffect } from 'react'
import { MapContainer, TileLayer, useMap } from 'react-leaflet'
import { VehicleLayer } from './VehicleLayer'
import { ParkingLayer } from './ParkingLayer'
import { RoadNetworkLayer } from './RoadNetworkLayer'
import { useSimulationStore } from '../../stores/simulationStore'
import 'leaflet/dist/leaflet.css'

// UCSD Campus center
const UCSD_CENTER: [number, number] = [32.8801, -117.234]
const DEFAULT_ZOOM = 15
const FOCUSED_ZOOM = 18

// Fix for Leaflet default marker icons
import L from 'leaflet'
import markerIcon from 'leaflet/dist/images/marker-icon.png'
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png'
import markerShadow from 'leaflet/dist/images/marker-shadow.png'

// @ts-expect-error - Fixing Leaflet icon issue
delete L.Icon.Default.prototype._getIconUrl
L.Icon.Default.mergeOptions({
  iconUrl: markerIcon,
  iconRetinaUrl: markerIcon2x,
  shadowUrl: markerShadow,
})

function MapEvents() {
  const map = useMap()
  const selectedLotId = useSimulationStore((state) => state.selectedLotId)
  const parkingLots = useSimulationStore((state) => state.parkingLots)
  const setSelectedLotId = useSimulationStore((state) => state.setSelectedLotId)

  useEffect(() => {
    // Fit bounds to UCSD campus on initial load
    const bounds = L.latLngBounds(
      [32.8678, -117.2456], // Southwest
      [32.8866, -117.222]  // Northeast
    )
    map.fitBounds(bounds, { padding: [20, 20] })
  }, [map])

  // Fly to selected lot when it changes
  useEffect(() => {
    if (selectedLotId) {
      const lot = parkingLots.find((l) => l.id === selectedLotId)
      if (lot) {
        map.flyTo([lot.location.lat, lot.location.lng], FOCUSED_ZOOM, {
          duration: 0.8,
        })
        // Clear selection after flying to prevent re-triggering
        setTimeout(() => setSelectedLotId(null), 1000)
      }
    }
  }, [selectedLotId, parkingLots, map, setSelectedLotId])

  return null
}

export function Map() {
  return (
    <MapContainer
      center={UCSD_CENTER}
      zoom={DEFAULT_ZOOM}
      className="h-full w-full"
      zoomControl={true}
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <MapEvents />
      <RoadNetworkLayer />
      <VehicleLayer />
      <ParkingLayer />
    </MapContainer>
  )
}
