import { useEffect, useRef, useState, useCallback } from 'react'
import maplibregl from 'maplibre-gl'
import { useTrackingStore } from '../../store/useTrackingStore'

const MAPTILER_KEY = 'MDIXEg5UmV9upE6Rj36U'
const STATUS_COLORS: Record<string, string> = {
  moving: '#22c55e', idle: '#eab308', offline: '#6b7280', alert: '#ef4444',
}

const MAP_STYLES: Record<string, { label: string; style: any }> = {
  satellite: { label: 'Satellite', style: {
    version: 8, sources: { 'google-s': { type: 'raster', tiles: ['https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}'], tileSize: 256, maxzoom: 22 } },
    layers: [{ id: 'google-s-layer', type: 'raster', source: 'google-s' }],
    glyphs: 'https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf'
  }},
  streets: { label: 'Streets', style: `https://api.maptiler.com/maps/streets-v2-dark/style.json?key=${MAPTILER_KEY}` },
}

export default function LiveMap() {
  const mapContainer = useRef<HTMLDivElement>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const styleReadyRef = useRef(false)
  const vehiclesRef = useRef<Record<string, any>>({})
  const selectedIdRef = useRef<string | null>(null)

  const vehicles = useTrackingStore((s) => s.vehicles)
  const selectedId = useTrackingStore((s) => s.selectedVehicleId)
  const selectVehicle = useTrackingStore((s) => s.selectVehicle)

  // Keep refs in sync without causing re-renders
  useEffect(() => { vehiclesRef.current = vehicles }, [vehicles])
  useEffect(() => { selectedIdRef.current = selectedId }, [selectedId])

  // ── Map initialization ─────────────────────────────────────────
  useEffect(() => {
    if (!mapContainer.current || mapRef.current) return

    const map = new maplibregl.Map({
      container: mapContainer.current,
      style: MAP_STYLES.satellite.style,
      center: [72.9525, 18.9555],
      zoom: 15,
      attributionControl: false,
      localIdeographFontFamily: 'sans-serif'
    })
    mapRef.current = map

    // Suppress harmless AbortError from Google tile loading
    map.on('error', (e) => {
      if (e?.error?.name !== 'AbortError') {
        console.warn('[LiveMap] Map error:', e.error?.message || e.error)
      }
    })

    map.on('style.load', () => {
      styleReadyRef.current = true
      _addVehicleSources(map)
      _addVehicleIcons(map)
    })

    map.on('click', 'vehicle-icons', (e) => {
      if (e.features?.[0]?.properties?.id) {
        selectVehicle(e.features[0].properties.id)
        map.flyTo({ center: e.lngLat, zoom: 18, duration: 1000 })
      }
    })

    map.on('mouseenter', 'vehicle-icons', () => { map.getCanvas().style.cursor = 'pointer' })
    map.on('mouseleave', 'vehicle-icons', () => { map.getCanvas().style.cursor = '' })

    return () => { map.remove(); mapRef.current = null }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // ── Sync vehicle positions every time they change ──────────────
  useEffect(() => {
    const map = mapRef.current
    if (!map || !map.isStyleLoaded() || !styleReadyRef.current) return
    if (!map.getSource('vehicles')) return

    const currentVehicles = vehiclesRef.current
    const currentSelected = selectedIdRef.current

    const features = Object.values(currentVehicles)
      .filter((v: any) => v.latitude != null && v.longitude != null)
      .map((v: any) => ({
        type: 'Feature' as const,
        geometry: { type: 'Point' as const, coordinates: [v.longitude, v.latitude] },
        properties: {
          id: v.vehicle_id, type: v.vehicle_type, status: v.status,
          heading: v.heading || 0, isSelected: v.vehicle_id === currentSelected ? 1 : 0
        }
      }))

    const trailFeatures = Object.values(currentVehicles)
      .filter((v: any) => v.trail && v.trail.length >= 2)
      .map((v: any) => ({
        type: 'Feature' as const,
        geometry: { type: 'LineString' as const, coordinates: v.trail },
        properties: { id: v.vehicle_id }
      }))

    try {
      ;(map.getSource('vehicles') as any).setData({ type: 'FeatureCollection', features })
      if (map.getSource('vehicle-trails')) {
        ;(map.getSource('vehicle-trails') as any).setData({ type: 'FeatureCollection', features: trailFeatures })
      }
    } catch {
      // Source may have been removed during style transition, ignore
    }
  }, [vehicles, selectedId])

  // ── Map style switching ────────────────────────────────────────
  const activeStyleRef = useRef('satellite')

  function changeStyle(newStyle: string) {
    const map = mapRef.current
    if (!map) return

    activeStyleRef.current = newStyle
    styleReadyRef.current = false

    map.off('style.load', _onStyleLoad)
    map.on('style.load', _onStyleLoad)
    map.setStyle(MAP_STYLES[newStyle].style)
  }

  const _onStyleLoad = useCallback(() => {
    const map = mapRef.current
    if (!map) return
    styleReadyRef.current = true
    _addVehicleIcons(map)
    _addVehicleSources(map)
  }, [])

  function _addVehicleIcons(map: maplibregl.Map) {
    Object.entries(STATUS_COLORS).forEach(([status, color]) => {
      const arrowSvg = `<svg width="40" height="40" viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg"><path d="M20,4 L34,34 L20,28 L6,34 Z" fill="${color}" stroke="white" stroke-width="2.5"/></svg>`
      const arrowImg = new Image(40, 40)
      arrowImg.onload = () => { if (map.getStyle() && !map.hasImage(`itv-${status}`)) map.addImage(`itv-${status}`, arrowImg) }
      arrowImg.src = `data:image/svg+xml;base64,${btoa(arrowSvg)}`

      const rtgSvg = `<svg width="40" height="40" viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg"><rect x="6" y="6" width="28" height="28" rx="5" fill="${color}" stroke="white" stroke-width="2.5"/><text x="20" y="26" text-anchor="middle" fill="white" font-size="16" font-family="sans-serif" font-weight="bold">R</text></svg>`
      const rtgImg = new Image(40, 40)
      rtgImg.onload = () => { if (map.getStyle() && !map.hasImage(`rtg-${status}`)) map.addImage(`rtg-${status}`, rtgImg) }
      rtgImg.src = `data:image/svg+xml;base64,${btoa(rtgSvg)}`
    })
  }

  function _addVehicleSources(map: maplibregl.Map) {
    if (!map.getSource('vehicle-trails')) {
      map.addSource('vehicle-trails', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addLayer({
        id: 'vehicle-trail-lines', type: 'line', source: 'vehicle-trails',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#ffffff', 'line-width': 2, 'line-opacity': 0.4 }
      })
    }

    if (!map.getSource('vehicles')) {
      map.addSource('vehicles', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })

      map.addLayer({
        id: 'vehicle-dots', type: 'circle', source: 'vehicles',
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 12, 6, 16, 10, 20, 16],
          'circle-color': ['case',
            ['==', ['get', 'status'], 'moving'], '#22c55e',
            ['==', ['get', 'status'], 'idle'], '#eab308',
            ['==', ['get', 'status'], 'alert'], '#ef4444',
            '#6b7280'
          ],
          'circle-stroke-width': 2, 'circle-stroke-color': '#ffffff'
        }
      })

      map.addLayer({
        id: 'vehicle-selection', type: 'circle', source: 'vehicles',
        filter: ['==', ['get', 'isSelected'], 1],
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 12, 15, 16, 22, 20, 35],
          'circle-color': '#3b82f6', 'circle-opacity': 0.4,
          'circle-stroke-width': 2, 'circle-stroke-color': '#ffffff'
        }
      })

      map.addLayer({
        id: 'vehicle-icons', type: 'symbol', source: 'vehicles',
        layout: {
          'icon-image': ['concat', ['case', ['==', ['get', 'type'], 'RTG'], 'rtg-', 'itv-'], ['get', 'status']],
          'icon-size': ['interpolate', ['linear'], ['zoom'], 12, 0.4, 16, 0.7, 20, 1.0],
          'icon-rotate': ['get', 'heading'], 'icon-rotation-alignment': 'map', 'icon-allow-overlap': true,
          'text-field': ['get', 'id'], 'text-size': 11, 'text-offset': [0, 1.8], 'text-anchor': 'top', 'text-allow-overlap': true
        },
        paint: { 'text-color': '#ffffff', 'text-halo-color': '#000000', 'text-halo-width': 1.5 }
      })
    }
  }

  function fitAll() {
    const map = mapRef.current
    if (!map) return
    const activeVehicles = Object.values(vehicles).filter((v: any) => v.latitude && v.longitude)
    if (activeVehicles.length === 0) return

    const bounds = new maplibregl.LngLatBounds()
    activeVehicles.forEach((v: any) => bounds.extend([v.longitude, v.latitude]))
    map.fitBounds(bounds, { padding: 50, maxZoom: 16 })
  }

  const [activeStyle, setActiveStyle] = useState('satellite')

  return (
    <div className="w-full h-full relative">
      <div ref={mapContainer} className="w-full h-full" />
      <div className="absolute top-2 right-2 z-10 flex flex-col gap-2">
        <div className="flex gap-1 bg-black/60 backdrop-blur rounded-lg p-1">
          {Object.entries(MAP_STYLES).map(([k, v]) => (
            <button
              key={k}
              onClick={() => { setActiveStyle(k); changeStyle(k) }}
              className={`px-2.5 py-1 text-[11px] font-medium rounded transition ${activeStyle === k ? 'bg-port-accent text-white' : 'text-gray-300 hover:bg-white/10'}`}
            >
              {v.label}
            </button>
          ))}
        </div>
        <button onClick={fitAll} className="bg-black/60 backdrop-blur text-white text-[11px] font-medium py-1.5 px-3 rounded-lg hover:bg-white/10 transition">Zoom to Fleet</button>
      </div>
    </div>
  )
}
