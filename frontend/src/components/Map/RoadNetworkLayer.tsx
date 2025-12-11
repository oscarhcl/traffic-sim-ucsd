import { useEffect, useRef, useState } from 'react'
import { useMap } from 'react-leaflet'
import L from 'leaflet'
import { api } from '../../services/api'

export function RoadNetworkLayer() {
  const map = useMap()
  const layerRef = useRef<L.GeoJSON | null>(null)
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    if (loaded) return

    const loadRoads = async () => {
      try {
        const geojson = await api.getRoadNetwork()

        if (geojson.features.length === 0) {
          console.log('No road network data available')
          return
        }

        // Create GeoJSON layer with styling
        const layer = L.geoJSON(geojson as GeoJSON.GeoJsonObject, {
          style: (feature) => {
            const highway = feature?.properties?.highway || 'residential'

            // Style roads based on type
            const styles: Record<string, L.PathOptions> = {
              motorway: { color: '#e892a2', weight: 4, opacity: 0.8 },
              trunk: { color: '#f9b29c', weight: 3.5, opacity: 0.8 },
              primary: { color: '#fcd6a4', weight: 3, opacity: 0.8 },
              secondary: { color: '#f7fabf', weight: 2.5, opacity: 0.8 },
              tertiary: { color: '#ffffff', weight: 2, opacity: 0.7 },
              residential: { color: '#ffffff', weight: 1.5, opacity: 0.6 },
              service: { color: '#ffffff', weight: 1, opacity: 0.5 },
              unclassified: { color: '#ffffff', weight: 1.5, opacity: 0.6 },
            }

            // Handle array of highway types
            const highwayType = Array.isArray(highway) ? highway[0] : highway

            return (
              styles[highwayType] || {
                color: '#888888',
                weight: 1,
                opacity: 0.5,
              }
            )
          },
          onEachFeature: (feature, layer) => {
            const name = feature.properties?.name
            if (name) {
              layer.bindTooltip(name, { sticky: true })
            }
          },
        })

        // Add to map below markers
        layer.addTo(map)
        layer.bringToBack()
        layerRef.current = layer

        setLoaded(true)
        console.log(`Loaded road network with ${geojson.features.length} roads`)
      } catch (error) {
        console.error('Failed to load road network:', error)
      }
    }

    loadRoads()

    return () => {
      if (layerRef.current) {
        map.removeLayer(layerRef.current)
      }
    }
  }, [map, loaded])

  return null
}
