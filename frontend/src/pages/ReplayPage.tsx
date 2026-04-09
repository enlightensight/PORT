import { useState, useEffect, useRef, useCallback } from 'react'
import maplibregl from 'maplibre-gl'
import type { Vehicle, Zone, ReplayData, TelemetryPoint } from '../types'

const MAPTILER_KEY = 'MDIXEg5UmV9upE6Rj36U'

const GOOGLE_SATELLITE_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  glyphs: 'https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf',
  sources: {
    'google-satellite': {
      type: 'raster',
      tiles: [
        'https://mt0.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
        'https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
        'https://mt2.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
        'https://mt3.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
      ],
      tileSize: 256,
      maxzoom: 22,
    },
  },
  layers: [
    {
      id: 'google-satellite-layer',
      type: 'raster',
      source: 'google-satellite',
      minzoom: 0,
      maxzoom: 22,
    },
  ],
}

const MAP_STYLES: Record<string, { label: string; style: string | maplibregl.StyleSpecification }> = {
  satellite: { label: 'Satellite', style: GOOGLE_SATELLITE_STYLE },
  streets: { label: 'Streets', style: `https://api.maptiler.com/maps/streets-v2-dark/style.json?key=${MAPTILER_KEY}` },
  topo: { label: 'Topo', style: `https://api.maptiler.com/maps/topo-v2/style.json?key=${MAPTILER_KEY}` },
}

const PORT_CENTER: [number, number] = [72.9505, 18.9515]

export default function ReplayPage() {
  const mapContainer = useRef<HTMLDivElement>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const markerRef = useRef<maplibregl.Marker | null>(null)
  const pathSourceAdded = useRef(false)
  const zonesAdded = useRef(false)

  const [vehicles, setVehicles] = useState<Vehicle[]>([])
  const [vehicleId, setVehicleId] = useState('')
  const [hours, setHours] = useState(24)
  const [replayData, setReplayData] = useState<ReplayData | null>(null)
  const [currentIndex, setCurrentIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(10)
  const [loading, setLoading] = useState(false)
  const [zones, setZones] = useState<Zone[]>([])
  const [activeStyle, setActiveStyle] = useState('satellite')
  const [activeJob, setActiveJob] = useState<any>(null)

  const getZoneCenter = (zoneId: string): [number, number] | null => {
    const zone = zones.find(z => z.zone_id === zoneId)
    if (!zone || zone.coordinates.length === 0) return null
    const lngs = zone.coordinates.map(c => c[0])
    const lats = zone.coordinates.map(c => c[1])
    return [
      (Math.min(...lngs) + Math.max(...lngs)) / 2,
      (Math.min(...lats) + Math.max(...lats)) / 2
    ]
  }

  // Init map
  useEffect(() => {
    if (!mapContainer.current || mapRef.current) return
    const map = new maplibregl.Map({
      container: mapContainer.current,
      style: MAP_STYLES.satellite.style,
      center: PORT_CENTER,
      zoom: 16,
      attributionControl: false,
    })
    map.addControl(new maplibregl.NavigationControl(), 'bottom-right')
    mapRef.current = map

    fetch('/api/zones').then(r => r.json()).then(setZones).catch(() => {})
    fetch('/api/vehicles').then(r => r.json()).then(data => {
      setVehicles(data)
      if (data.length > 0) setVehicleId(data[0].vehicle_id)
    }).catch(() => {})

    return () => { map.remove(); mapRef.current = null }
  }, [])

  // Switch map style
  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    const style = MAP_STYLES[activeStyle]
    if (!style) return

    const center = map.getCenter()
    const zoom = map.getZoom()
    zonesAdded.current = false
    if (markerRef.current) { markerRef.current.remove(); markerRef.current = null }

    map.setStyle(style.style)
    map.once('styledata', () => {
      map.setCenter(center)
      map.setZoom(zoom)
    })
  }, [activeStyle])

  // Update active job based on current index
  useEffect(() => {
    if (!replayData || !replayData.points[currentIndex]) {
      setActiveJob(null)
      return
    }
    const currentTime = new Date(replayData.points[currentIndex].time).getTime()
    const job = [...replayData.jobs].reverse().find(j => new Date(j.assigned_at).getTime() <= currentTime)
    setActiveJob(job || null)
  }, [currentIndex, replayData])

  // Draw job markers and route
  useEffect(() => {
    const map = mapRef.current
    if (!map || !map.isStyleLoaded()) return

    if (map.getLayer('job-route')) map.removeLayer('job-route')
    if (map.getSource('job-route')) map.removeSource('job-route')
    map.getCanvas().querySelectorAll('.job-marker').forEach(el => el.remove())

    if (!activeJob) return

    const pickup = getZoneCenter(activeJob.pickup_zone)
    const drop = getZoneCenter(activeJob.drop_zone)

    if (pickup && drop) {
      map.addSource('job-route', {
        type: 'geojson',
        data: {
          type: 'Feature',
          geometry: { type: 'LineString', coordinates: [pickup, drop] },
          properties: {}
        }
      })
      map.addLayer({
        id: 'job-route', type: 'line', source: 'job-route',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#f59e0b', 'line-width': 3, 'line-dasharray': [2, 1], 'line-opacity': 0.6 }
      })

      // Pickup Marker
      const pEl = document.createElement('div')
      pEl.className = 'job-marker'
      pEl.style.cssText = 'width:24px;height:24px;background:#ef4444;border:2px solid white;border-radius:50%;display:flex;align-items:center;justify-content:center;color:white;font-weight:bold;font-size:12px;box-shadow:0 0 10px rgba(0,0,0,0.5);'
      pEl.innerText = 'P'
      new maplibregl.Marker({ element: pEl }).setLngLat(pickup).addTo(map)

      // Drop Marker
      const dEl = document.createElement('div')
      dEl.className = 'job-marker'
      dEl.style.cssText = 'width:24px;height:24px;background:#22c55e;border:2px solid white;border-radius:50%;display:flex;align-items:center;justify-content:center;color:white;font-weight:bold;font-size:12px;box-shadow:0 0 10px rgba(0,0,0,0.5);'
      dEl.innerText = 'D'
      new maplibregl.Marker({ element: dEl }).setLngLat(drop).addTo(map)
    }
  }, [activeJob, zones, activeStyle])

  // Draw zones
  useEffect(() => {
    const map = mapRef.current
    if (!map || zones.length === 0) return
    const apply = () => {
      if (!map.isStyleLoaded()) { map.once('styledata', apply); return }
      zones.forEach(zone => {
        const src = `rz-${zone.zone_id}`
        if (map.getSource(src)) return
        map.addSource(src, {
          type: 'geojson',
          data: {
            type: 'Feature', properties: {},
            geometry: { type: 'Polygon', coordinates: [zone.coordinates.map(([a,b]) => [a,b])] }
          }
        })
        map.addLayer({ id: `${src}-fill`, type: 'fill', source: src, paint: { 'fill-color': zone.color, 'fill-opacity': 0.2 } })
        map.addLayer({ id: `${src}-line`, type: 'line', source: src, paint: { 'line-color': zone.color, 'line-width': 2, 'line-opacity': 0.8 } })
        map.addLayer({ id: `${src}-label`, type: 'symbol', source: src, layout: { 'text-field': zone.zone_name, 'text-size': 11, 'text-font': ['Open Sans Bold'] }, paint: { 'text-color': '#ffffff', 'text-halo-color': '#000000', 'text-halo-width': 2 } })
      })
    }
    apply()
  }, [zones, activeStyle])

  // Fetch replay
  const fetchReplay = useCallback(async () => {
    setLoading(true)
    setPlaying(false)
    setCurrentIndex(0)
    if (markerRef.current) { markerRef.current.remove(); markerRef.current = null }
    try {
      const resp = await fetch(`/api/replay/${vehicleId}?hours=${hours}`)
      const data: ReplayData = await resp.json()
      setReplayData(data)
    } catch (e) {
      console.error(e)
    }
    setLoading(false)
  }, [vehicleId, hours])

  // Draw path when replay data changes
  useEffect(() => {
    const map = mapRef.current
    if (!map || !replayData || replayData.points.length === 0) return

    const coords = replayData.points.map(p => [p.longitude, p.latitude] as [number, number])

    const apply = () => {
      if (!map.isStyleLoaded()) { map.once('styledata', apply); return }

      if (map.getLayer('replay-path')) map.removeLayer('replay-path')
      if (map.getSource('replay-path')) map.removeSource('replay-path')

      map.addSource('replay-path', {
        type: 'geojson',
        data: { type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: coords } }
      })
      map.addLayer({
        id: 'replay-path', type: 'line', source: 'replay-path',
        paint: { 'line-color': '#3b82f6', 'line-width': 2, 'line-opacity': 0.4 }
      })

      // Ensure trail source/layer exists
      if (!map.getSource('replay-trail')) {
        map.addSource('replay-trail', {
          type: 'geojson',
          data: { type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: [] } }
        })
        map.addLayer({
          id: 'replay-trail', type: 'line', source: 'replay-trail',
          paint: { 'line-color': '#3b82f6', 'line-width': 4, 'line-opacity': 0.8 }
        })
      }

      // Fit to path bounds if not playing
      if (!playing) {
        const bounds = new maplibregl.LngLatBounds()
        coords.forEach(c => bounds.extend(c))
        map.fitBounds(bounds, { padding: 60 })
      }
    }
    apply()
  }, [replayData, activeStyle])

  // Animate playback
  useEffect(() => {
    if (!playing || !replayData || replayData.points.length === 0) return

    const interval = setInterval(() => {
      setCurrentIndex(prev => {
        if (prev >= replayData.points.length - 1) {
          setPlaying(false)
          return prev
        }
        return prev + 1
      })
    }, 100 / speed)

    return () => clearInterval(interval)
  }, [playing, replayData, speed])

  // Update marker position and trail
  useEffect(() => {
    const map = mapRef.current
    if (!map || !replayData || replayData.points.length === 0) return

    const point = replayData.points[currentIndex]
    if (!point) return

    // Update marker
    if (!markerRef.current) {
      const el = document.createElement('div')
      el.className = 'replay-marker-el'
      el.style.cssText = 'width:32px;height:32px;display:flex;align-items:center;justify-content:center;filter: drop-shadow(0 0 4px rgba(0,0,0,0.5));'
      el.innerHTML = `<svg width="32" height="32" viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg"><path d="M20,4 L34,34 L20,28 L6,34 Z" fill="#3b82f6" stroke="white" stroke-width="2.5"/></svg>`
      markerRef.current = new maplibregl.Marker({ element: el, rotationAlignment: 'map' })
        .setLngLat([point.longitude, point.latitude])
        .setRotation(point.heading || 0)
        .addTo(map)
    } else {
      markerRef.current.setLngLat([point.longitude, point.latitude])
      markerRef.current.setRotation(point.heading || 0)
    }

    // Update trail (last 20 points)
    const trailCoords = replayData.points
      .slice(Math.max(0, currentIndex - 20), currentIndex + 1)
      .map(p => [p.longitude, p.latitude])

    const src = map.getSource('replay-trail') as any
    if (src && trailCoords.length >= 2) {
      src.setData({
        type: 'Feature', geometry: { type: 'LineString', coordinates: trailCoords }
      })
    } else if (src) {
      src.setData({ type: 'FeatureCollection', features: [] })
    }

    // Auto-center during playback
    if (playing) {
      map.easeTo({ center: [point.longitude, point.latitude], duration: 100, easing: t => t })
    }
  }, [currentIndex, replayData, playing])


  const currentPoint = replayData?.points[currentIndex]
  const progress = replayData ? (currentIndex / Math.max(replayData.points.length - 1, 1)) * 100 : 0

  return (
    <div className="h-full flex flex-col">
      {/* Controls */}
      <div className="h-14 bg-port-panel border-b border-port-border flex items-center gap-4 px-4 shrink-0">
        <select
          value={vehicleId}
          onChange={e => setVehicleId(e.target.value)}
          className="bg-gray-800 border border-gray-600 rounded px-2 py-1 text-xs text-white"
        >
          {vehicles.map(v => <option key={v.vehicle_id} value={v.vehicle_id}>{v.vehicle_id}</option>)}
        </select>
        <select
          value={hours}
          onChange={e => setHours(Number(e.target.value))}
          className="bg-gray-800 border border-gray-600 rounded px-2 py-1 text-xs text-white"
        >
          <option value={1}>Last 1 hour</option>
          <option value={4}>Last 4 hours</option>
          <option value={8}>Last 8 hours</option>
          <option value={24}>Last 24 hours</option>
        </select>
        <button
          onClick={fetchReplay}
          disabled={loading}
          className="bg-port-accent hover:bg-blue-600 text-white text-xs px-3 py-1 rounded disabled:opacity-50"
        >
          {loading ? 'Loading...' : 'Load Replay'}
        </button>

        <div className="w-px h-6 bg-port-border" />

        <button
          onClick={() => setPlaying(!playing)}
          disabled={!replayData || replayData.points.length === 0}
          className="bg-gray-700 hover:bg-gray-600 text-white text-xs px-3 py-1 rounded disabled:opacity-50"
        >
          {playing ? '\u23F8 Pause' : '\u25B6 Play'}
        </button>
        <button
          onClick={() => { setCurrentIndex(0); setPlaying(false) }}
          disabled={!replayData}
          className="bg-gray-700 hover:bg-gray-600 text-white text-xs px-3 py-1 rounded disabled:opacity-50"
        >
          \u23EE Reset
        </button>

        <div className="flex items-center gap-1">
          <span className="text-xs text-gray-400">Speed:</span>
          {[1, 5, 10, 20].map(s => (
            <button
              key={s}
              onClick={() => setSpeed(s)}
              className={`text-xs px-2 py-0.5 rounded ${speed === s ? 'bg-port-accent text-white' : 'bg-gray-700 text-gray-300'}`}
            >
              {s}x
            </button>
          ))}
        </div>

        {currentPoint && (
          <div className="ml-auto text-xs text-gray-400">
            {new Date(currentPoint.time).toLocaleTimeString()} &middot;{' '}
            {currentPoint.speed.toFixed(0)} km/h &middot;{' '}
            {currentPoint.zone_id || 'No zone'} &middot;{' '}
            {currentIndex + 1}/{replayData?.points.length || 0}
          </div>
        )}
      </div>

      {/* Progress bar */}
      {replayData && (
        <div className="h-1 bg-gray-800 shrink-0">
          <div className="h-full bg-port-accent transition-all" style={{ width: `${progress}%` }} />
        </div>
      )}

      {/* Map */}
      <div className="flex-1 relative">
        <div ref={mapContainer} className="w-full h-full" />
        {/* Map Style Switcher */}
        <div className="absolute top-2 right-2 z-10 flex gap-1 bg-black/60 backdrop-blur rounded-lg p-1">
          {Object.entries(MAP_STYLES).map(([key, { label }]) => (
            <button
              key={key}
              onClick={() => setActiveStyle(key)}
              className={`px-2.5 py-1 text-[11px] font-medium rounded transition ${
                activeStyle === key
                  ? 'bg-port-accent text-white'
                  : 'text-gray-300 hover:bg-white/10'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Timeline scrubber */}
      {replayData && replayData.points.length > 0 && (
        <div className="h-10 bg-port-panel border-t border-port-border flex items-center px-4 gap-3 shrink-0">
          <span className="text-xs text-gray-500 w-16">
            {replayData.points[0] ? new Date(replayData.points[0].time).toLocaleTimeString() : ''}
          </span>
          <input
            type="range"
            min={0}
            max={replayData.points.length - 1}
            value={currentIndex}
            onChange={e => { setCurrentIndex(Number(e.target.value)); setPlaying(false) }}
            className="flex-1 accent-port-accent"
          />
          <span className="text-xs text-gray-500 w-16 text-right">
            {replayData.points[replayData.points.length - 1]
              ? new Date(replayData.points[replayData.points.length - 1].time).toLocaleTimeString()
              : ''}
          </span>
        </div>
      )}
    </div>
  )
}
