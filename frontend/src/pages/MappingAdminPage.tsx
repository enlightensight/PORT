import { useEffect, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'

type DrawTool = 'select' | 'lane' | 'zone'

interface Lane {
  lane_id: string
  lane_name: string
  lane_type: string
  one_way: boolean
  coordinates: [number, number][]
}

interface Zone {
  zone_id: string
  zone_name: string
  zone_type: string
  color: string
  coordinates: [number, number][]
}

const GOOGLE_SATELLITE_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    'satellite': {
      type: 'raster',
      tiles: [
        'https://mt0.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
        'https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
      ],
      tileSize: 256,
      maxzoom: 22,
    },
  },
  layers: [{
    id: 'satellite-layer',
    type: 'raster',
    source: 'satellite',
    minzoom: 0,
    maxzoom: 22,
  }],
}

const STREETS_STYLE: string = 'https://demotiles.maplibre.org/style.json'

export default function TerminalMappingAdmin() {
  const mapContainer = useRef<HTMLDivElement>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const clickHandlerRef = useRef<((e: maplibregl.MapMouseEvent) => void) | null>(null)
  const contextMenuHandlerRef = useRef<((e: maplibregl.MapMouseEvent) => void) | null>(null)
  
  const [adminKey, setAdminKey] = useState(() => localStorage.getItem('mapping_admin_key') || '')
  const [adminKeyInput, setAdminKeyInput] = useState('')
  const [drawTool, setDrawTool] = useState<DrawTool>('select')
  const [mapStyle, setMapStyle] = useState<string>('satellite')
  const [draftPoints, setDraftPoints] = useState<[number, number][]>([])
  const [lanes, setLanes] = useState<Lane[]>([])
  const [zones, setZones] = useState<Zone[]>([])
  const [message, setMessage] = useState({ type: '', text: '' })
  const [loading, setLoading] = useState(false)
  const [viewMode, setViewMode] = useState<'lanes' | 'zones' | 'both'>('both')
  
  const [laneForm, setLaneForm] = useState({
    lane_id: '',
    lane_name: '',
    lane_type: 'road',
    one_way: false,
    speed_limit: 20,
  })

  const [zoneForm, setZoneForm] = useState({
    zone_id: '',
    zone_name: '',
    zone_type: 'yard',
    color: '#3b82f6',
  })

  // Initialize map
  useEffect(() => {
    if (!mapContainer.current || mapRef.current) return

    const map = new maplibregl.Map({
      container: mapContainer.current,
      style: mapStyle === 'satellite' ? GOOGLE_SATELLITE_STYLE : STREETS_STYLE,
      center: [72.9525, 18.9555],
      zoom: 17,
      attributionControl: false,
    })

    map.addControl(new maplibregl.NavigationControl(), 'top-right')
    map.addControl(new maplibregl.ScaleControl(), 'bottom-left')

    // Store handlers in refs so they can be updated
    clickHandlerRef.current = (e: maplibregl.MapMouseEvent) => {
      if (drawTool === 'select') return
      const point: [number, number] = [e.lngLat.lng, e.lngLat.lat]
      setDraftPoints(prev => {
        const newPoints = [...prev, point]
        console.log('Point added:', point, 'Total:', newPoints.length)
        return newPoints
      })
    }

    contextMenuHandlerRef.current = (e: maplibregl.MapMouseEvent) => {
      e.preventDefault()
      const minPoints = drawTool === 'zone' ? 3 : 2
      if (draftPoints.length >= minPoints) {
        console.log('Finished drawing with', draftPoints.length, 'points')
        setMessage({ type: 'success', text: `Drawing complete: ${draftPoints.length} points. Fill in details and save.` })
      }
    }

    map.on('click', clickHandlerRef.current)
    map.on('contextmenu', contextMenuHandlerRef.current)

    mapRef.current = map

    return () => {
      if (clickHandlerRef.current) map.off('click', clickHandlerRef.current)
      if (contextMenuHandlerRef.current) map.off('contextmenu', contextMenuHandlerRef.current)
      map.remove()
      mapRef.current = null
    }
  }, [])

  // Update click handler when drawTool changes
  useEffect(() => {
    if (!mapRef.current || !clickHandlerRef.current) return
    const map = mapRef.current
    
    // Remove and re-add click handler
    map.off('click', clickHandlerRef.current)
    clickHandlerRef.current = (e: maplibregl.MapMouseEvent) => {
      if (drawTool === 'select') return
      const point: [number, number] = [e.lngLat.lng, e.lngLat.lat]
      setDraftPoints(prev => {
        const newPoints = [...prev, point]
        console.log('Point added:', point, 'Total:', newPoints.length)
        return newPoints
      })
    }
    map.on('click', clickHandlerRef.current)
  }, [drawTool])

  // Update map style
  useEffect(() => {
    if (!mapRef.current) return
    const map = mapRef.current
    const center = map.getCenter()
    const zoom = map.getZoom()
    
    const newStyle = mapStyle === 'satellite' ? GOOGLE_SATELLITE_STYLE : STREETS_STYLE
    map.setStyle(newStyle as any)
    map.once('style.load', () => {
      map.setCenter(center)
      map.setZoom(zoom)
      // Re-add click handler after style change
      if (clickHandlerRef.current) {
        map.on('click', clickHandlerRef.current)
      }
      renderLayers()
    })
  }, [mapStyle])

  // Render layers when data changes
  useEffect(() => {
    renderLayers()
  }, [lanes, zones, draftPoints, viewMode])

  // Load data when admin key changes
  useEffect(() => {
    if (adminKey) {
      loadLanes()
      loadZones()
    }
  }, [adminKey])

  const renderLayers = () => {
    const map = mapRef.current
    if (!map || !map.isStyleLoaded()) return

    // IMPORTANT: Remove layers FIRST, then sources (MapLibre requirement)
    const layersToRemove = [
      'lanes-layer',
      'zones-fill-layer',
      'zones-outline-layer',
      'draft-layer',
      'draft-outline-layer',
      'draft-outline-layer-poly',
    ]
    layersToRemove.forEach(id => {
      if (map.getLayer(id)) {
        try {
          map.removeLayer(id)
        } catch (e) {
          // Layer might not exist, ignore
        }
      }
    })

    const sourcesToRemove = ['lanes-source', 'zones-source', 'draft-source']
    sourcesToRemove.forEach(id => {
      if (map.getSource(id)) {
        try {
          map.removeSource(id)
        } catch (e) {
          // Source might not exist, ignore
        }
      }
    })

    // Add lanes layer
    if (viewMode === 'lanes' || viewMode === 'both') {
      const laneGeoJSON = {
        type: 'FeatureCollection' as const,
        features: lanes.map(lane => ({
          type: 'Feature' as const,
          properties: { id: lane.lane_id },
          geometry: {
            type: 'LineString' as const,
            coordinates: lane.coordinates,
          },
        })),
      }

      map.addSource('lanes-source', {
        type: 'geojson',
        data: laneGeoJSON as any,
      })

      map.addLayer({
        id: 'lanes-layer',
        type: 'line',
        source: 'lanes-source',
        paint: {
          'line-color': '#10b981',
          'line-width': 4,
          'line-opacity': 0.9,
        },
      })
    }

    // Add zones layer
    if (viewMode === 'zones' || viewMode === 'both') {
      const zoneGeoJSON = {
        type: 'FeatureCollection' as const,
        features: zones.map(zone => ({
          type: 'Feature' as const,
          properties: { id: zone.zone_id, color: zone.color },
          geometry: {
            type: 'Polygon' as const,
            coordinates: [zone.coordinates],
          },
        })),
      }

      map.addSource('zones-source', {
        type: 'geojson',
        data: zoneGeoJSON as any,
      })

      map.addLayer({
        id: 'zones-fill-layer',
        type: 'fill',
        source: 'zones-source',
        paint: {
          'fill-color': ['get', 'color'],
          'fill-opacity': 0.25,
        },
      })

      map.addLayer({
        id: 'zones-outline-layer',
        type: 'line',
        source: 'zones-source',
        paint: {
          'line-color': ['get', 'color'],
          'line-width': 2,
          'line-opacity': 0.8,
        },
      })
    }

    // Add draft layer
    if (draftPoints.length > 0) {
      const isPolygon = drawTool === 'zone' && draftPoints.length >= 3
      const coordinates = isPolygon 
        ? [...draftPoints, draftPoints[0]]
        : draftPoints

      const draftGeoJSON = {
        type: 'FeatureCollection' as const,
        features: [{
          type: 'Feature' as const,
          properties: {},
          geometry: {
            type: isPolygon ? 'Polygon' : 'LineString',
            coordinates: isPolygon ? [coordinates] : coordinates,
          },
        }],
      }

      map.addSource('draft-source', {
        type: 'geojson',
        data: draftGeoJSON as any,
      })

      if (isPolygon) {
        map.addLayer({
          id: 'draft-layer',
          type: 'fill',
          source: 'draft-source',
          paint: {
            'fill-color': '#f59e0b',
            'fill-opacity': 0.35,
          },
        })
      }

      map.addLayer({
        id: isPolygon ? 'draft-outline-layer-poly' : 'draft-outline-layer',
        type: 'line',
        source: 'draft-source',
        paint: {
          'line-color': '#f59e0b',
          'line-width': 3,
          'line-opacity': 0.9,
          'line-dasharray': isPolygon ? [] : [2, 2],
        },
      })
    }
  }

  const requestApi = async (url: string, options: RequestInit = {}) => {
    const fullUrl = url.startsWith('/') ? url : `${window.location.origin}${url}`
    const headers = {
      ...options.headers,
      'X-Admin-Key': adminKey,
    }

    console.log(`[requestApi] ${options.method || 'GET'} ${fullUrl}`, options.body ? JSON.parse(options.body as string) : '')
    const response = await fetch(fullUrl, { ...options, headers })
    if (!response.ok) {
      let detail = `HTTP ${response.status}`
      try {
        const body = await response.json()
        detail = body.detail || body.message || detail
      } catch {
        // not JSON
      }
      throw new Error(detail)
    }
    return response.json()
  }

  const loadLanes = async () => {
    try {
      setLoading(true)
      const data = await requestApi('/api/admin/mapping/lanes')
      setLanes(data)
      setMessage({ type: 'success', text: `Loaded ${data.length} lanes` })
    } catch (err) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Failed to load lanes' })
    } finally {
      setLoading(false)
    }
  }

  const loadZones = async () => {
    try {
      setLoading(true)
      const data = await requestApi('/api/admin/mapping/zones')
      setZones(data.map((z: any) => ({
        zone_id: z.zone_id,
        zone_name: z.zone_name,
        zone_type: z.zone_type,
        color: z.color || '#3b82f6',
        coordinates: z.coordinates,
      })))
      setMessage({ type: 'success', text: `Loaded ${data.length} zones` })
    } catch (err) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Failed to load zones' })
    } finally {
      setLoading(false)
    }
  }

  const saveLane = async () => {
    if (!adminKey) {
      setMessage({ type: 'error', text: '⚠️ Enter admin key first!' })
      return
    }
    if (!laneForm.lane_id || draftPoints.length < 2) {
      setMessage({ type: 'error', text: 'Lane ID required and need at least 2 points' })
      return
    }

    try {
      setLoading(true)
      await requestApi('/api/admin/mapping/lanes', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          lane_id: laneForm.lane_id,
          lane_name: laneForm.lane_name || null,
          lane_type: laneForm.lane_type,
          one_way: laneForm.one_way,
          speed_limit_kmh: laneForm.speed_limit,
          coordinates: draftPoints,
        }),
      })

      setMessage({ type: 'success', text: `✅ Lane "${laneForm.lane_id}" saved successfully!` })
      setDraftPoints([])
      setDrawTool('select')
      setLaneForm({ lane_id: '', lane_name: '', lane_type: 'road', one_way: false, speed_limit: 20 })
      await loadLanes()
    } catch (err) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Failed to save lane' })
    } finally {
      setLoading(false)
    }
  }

  const deleteLane = async (laneId: string) => {
    if (!confirm(`Delete lane "${laneId}"?`)) return

    try {
      setLoading(true)
      await requestApi(`/api/admin/mapping/lanes/${laneId}`, { method: 'DELETE' })
      setMessage({ type: 'success', text: `Lane "${laneId}" deleted` })
      await loadLanes()
    } catch (err) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Failed to delete lane' })
    } finally {
      setLoading(false)
    }
  }

  const saveZone = async () => {
    if (!adminKey) {
      setMessage({ type: 'error', text: '⚠️ Enter admin key first!' })
      return
    }
    if (!zoneForm.zone_id || draftPoints.length < 3) {
      setMessage({ type: 'error', text: 'Zone ID required and need at least 3 points' })
      return
    }

    try {
      setLoading(true)
      // Close the polygon by adding first point at end if not already closed
      const coords = [...draftPoints]
      if (coords[0][0] !== coords[coords.length - 1][0] || coords[0][1] !== coords[coords.length - 1][1]) {
        coords.push(coords[0])
      }

      console.log('[Zone Save] Saving zone:', zoneForm.zone_id, 'with', coords.length, 'points')
      await requestApi('/api/admin/mapping/zones', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          zone_id: zoneForm.zone_id,
          zone_name: zoneForm.zone_name || zoneForm.zone_id,
          zone_type: zoneForm.zone_type,
          color: zoneForm.color,
          coordinates: coords,
        }),
      })

      setMessage({ type: 'success', text: `✅ Zone "${zoneForm.zone_id}" saved successfully!` })
      setDraftPoints([])
      setDrawTool('select')
      setZoneForm({ zone_id: '', zone_name: '', zone_type: 'yard', color: '#3b82f6' })
      await loadZones()
    } catch (err) {
      console.error('[Zone Save] Error:', err)
      setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Failed to save zone' })
    } finally {
      setLoading(false)
    }
  }

  const deleteZone = async (zoneId: string) => {
    if (!confirm(`Delete zone "${zoneId}"?`)) return

    try {
      setLoading(true)
      await requestApi(`/api/admin/mapping/zones/${zoneId}`, { method: 'DELETE' })
      setMessage({ type: 'success', text: `Zone "${zoneId}" deleted` })
      await loadZones()
    } catch (err) {
      setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Failed to delete zone' })
    } finally {
      setLoading(false)
    }
  }

  const applyAdminKey = () => {
    if (!adminKeyInput.trim()) return
    localStorage.setItem('mapping_admin_key', adminKeyInput.trim())
    setAdminKey(adminKeyInput.trim())
    setMessage({ type: 'success', text: '✅ Admin key applied!' })
  }

  const undoLastPoint = () => {
    setDraftPoints(prev => prev.slice(0, -1))
  }

  const clearDraft = () => {
    setDraftPoints([])
  }

  const setTool = (tool: DrawTool) => {
    setDrawTool(tool)
    if (tool !== 'select') {
      clearDraft()
      setLaneForm({ lane_id: '', lane_name: '', lane_type: 'road', one_way: false, speed_limit: 20 })
      setZoneForm({ zone_id: '', zone_name: '', zone_type: 'yard', color: '#3b82f6' })
      setMessage({ type: 'info', text: `Click on map to draw ${tool === 'lane' ? 'lane' : 'zone'}. Right-click to finish.` })
    }
  }

  return (
    <div className="h-screen w-screen flex bg-gray-900 text-white overflow-hidden">
      {/* Left Sidebar */}
      <div className="w-80 bg-gray-800 border-r border-gray-700 flex flex-col">
        {/* Header */}
        <div className="p-4 border-b border-gray-700 bg-gray-850">
          <h1 className="text-xl font-bold text-emerald-400">🗺️ Terminal Mapper</h1>
          <p className="text-xs text-gray-400 mt-1">Draw lanes & zones on satellite imagery</p>
        </div>

        {/* Admin Key */}
        <div className="p-4 border-b border-gray-700">
          <label className="text-xs text-gray-400 mb-2 block">Admin Key</label>
          <div className="flex gap-2">
            <input
              type="password"
              value={adminKeyInput}
              onChange={(e) => setAdminKeyInput(e.target.value)}
              placeholder="Enter admin key"
              className="flex-1 bg-gray-700 border border-gray-600 rounded px-3 py-2 text-sm focus:outline-none focus:border-emerald-500"
            />
            <button
              onClick={applyAdminKey}
              className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 rounded text-sm font-medium transition"
            >
              Apply
            </button>
          </div>
        </div>

        {/* Drawing Tools */}
        <div className="p-4 border-b border-gray-700">
          <label className="text-xs text-gray-400 mb-2 block">Drawing Tools</label>
          <div className="grid grid-cols-2 gap-2">
            <button
              onClick={() => setTool('select')}
              className={`p-3 rounded text-sm font-medium transition ${
                drawTool === 'select' ? 'bg-blue-600 text-white ring-2 ring-blue-400' : 'bg-gray-700 hover:bg-gray-600'
              }`}
            >
              🖱️ Select
            </button>
            <button
              onClick={() => setTool('lane')}
              className={`p-3 rounded text-sm font-medium transition ${
                drawTool === 'lane' ? 'bg-green-600 text-white ring-2 ring-green-400' : 'bg-gray-700 hover:bg-gray-600'
              }`}
            >
              🛣️ Lane
            </button>
            <button
              onClick={() => setTool('zone')}
              className={`p-3 rounded text-sm font-medium transition col-span-2 ${
                drawTool === 'zone' ? 'bg-purple-600 text-white ring-2 ring-purple-400' : 'bg-gray-700 hover:bg-gray-600'
              }`}
            >
              📦 Zone
            </button>
          </div>

          {/* Drawing Status */}
          {drawTool !== 'select' && (
            <div className="mt-3 p-3 bg-gray-700/50 rounded border border-gray-600">
              <div className="flex justify-between items-center mb-2">
                <span className="text-xs text-gray-300">
                  Mode: <span className="text-yellow-400 font-bold">{drawTool.toUpperCase()}</span>
                </span>
                <span className="text-xs bg-gray-600 px-2 py-1 rounded">
                  {draftPoints.length} points
                </span>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={undoLastPoint}
                  disabled={draftPoints.length === 0}
                  className="flex-1 px-3 py-2 bg-gray-600 hover:bg-gray-500 disabled:opacity-50 disabled:cursor-not-allowed rounded text-xs transition"
                >
                  ↩️ Undo
                </button>
                <button
                  onClick={clearDraft}
                  className="flex-1 px-3 py-2 bg-red-600 hover:bg-red-700 rounded text-xs transition"
                >
                  🗑️ Clear
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Map Style */}
        <div className="p-4 border-b border-gray-700">
          <label className="text-xs text-gray-400 mb-2 block">Map Style</label>
          <div className="flex gap-2">
            <button
              onClick={() => setMapStyle('satellite')}
              className={`flex-1 px-3 py-2 rounded text-xs font-medium transition ${
                mapStyle === 'satellite' ? 'bg-blue-600 text-white' : 'bg-gray-700 hover:bg-gray-600'
              }`}
            >
              🛰️ Satellite
            </button>
            <button
              onClick={() => setMapStyle('streets')}
              className={`flex-1 px-3 py-2 rounded text-xs font-medium transition ${
                mapStyle === 'streets' ? 'bg-blue-600 text-white' : 'bg-gray-700 hover:bg-gray-600'
              }`}
            >
              🗺️ Streets
            </button>
          </div>
        </div>

        {/* View Mode */}
        <div className="p-4 border-b border-gray-700">
          <label className="text-xs text-gray-400 mb-2 block">Show Layers</label>
          <div className="flex gap-2">
            <button
              onClick={() => setViewMode('both')}
              className={`flex-1 px-3 py-2 rounded text-xs transition ${
                viewMode === 'both' ? 'bg-blue-600 text-white' : 'bg-gray-700 hover:bg-gray-600'
              }`}
            >
              Both
            </button>
            <button
              onClick={() => setViewMode('lanes')}
              className={`flex-1 px-3 py-2 rounded text-xs transition ${
                viewMode === 'lanes' ? 'bg-green-600 text-white' : 'bg-gray-700 hover:bg-gray-600'
              }`}
            >
              Lanes
            </button>
            <button
              onClick={() => setViewMode('zones')}
              className={`flex-1 px-3 py-2 rounded text-xs transition ${
                viewMode === 'zones' ? 'bg-purple-600 text-white' : 'bg-gray-700 hover:bg-gray-600'
              }`}
            >
              Zones
            </button>
          </div>
        </div>

        {/* Lane Form */}
        {drawTool === 'lane' && draftPoints.length >= 2 && (
          <div className="p-4 border-b border-gray-700 bg-green-900/20">
            <h3 className="text-sm font-bold text-green-400 mb-3">💾 Save Lane</h3>
            <div className="space-y-2">
              <input
                value={laneForm.lane_id}
                onChange={(e) => setLaneForm(f => ({ ...f, lane_id: e.target.value }))}
                placeholder="Lane ID (e.g., L-MAIN-01)"
                className="w-full bg-gray-700 border border-gray-600 rounded px-3 py-2 text-sm focus:outline-none focus:border-green-500"
              />
              <input
                value={laneForm.lane_name}
                onChange={(e) => setLaneForm(f => ({ ...f, lane_name: e.target.value }))}
                placeholder="Lane Name (optional)"
                className="w-full bg-gray-700 border border-gray-600 rounded px-3 py-2 text-sm focus:outline-none focus:border-green-500"
              />
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={laneForm.lane_type}
                  onChange={(e) => setLaneForm(f => ({ ...f, lane_type: e.target.value }))}
                  className="bg-gray-700 border border-gray-600 rounded px-3 py-2 text-sm focus:outline-none focus:border-green-500"
                >
                  <option value="road">Road</option>
                  <option value="berth">Berth Access</option>
                  <option value="yard">Yard Road</option>
                  <option value="gate">Gate Road</option>
                </select>
                <input
                  type="number"
                  value={laneForm.speed_limit}
                  onChange={(e) => setLaneForm(f => ({ ...f, speed_limit: parseInt(e.target.value) }))}
                  placeholder="Speed (km/h)"
                  className="bg-gray-700 border border-gray-600 rounded px-3 py-2 text-sm focus:outline-none focus:border-green-500"
                />
              </div>
              <label className="flex items-center gap-2 text-sm cursor-pointer">
                <input
                  type="checkbox"
                  checked={laneForm.one_way}
                  onChange={(e) => setLaneForm(f => ({ ...f, one_way: e.target.checked }))}
                  className="w-4 h-4 accent-green-500"
                />
                One-way lane
              </label>
              <button
                onClick={saveLane}
                disabled={loading || !laneForm.lane_id}
                className="w-full px-4 py-3 bg-green-600 hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed rounded text-sm font-bold transition"
              >
                💾 Save Lane ({draftPoints.length} points)
              </button>
            </div>
          </div>
        )}

        {/* Zone Form */}
        {drawTool === 'zone' && draftPoints.length >= 3 && (
          <div className="p-4 border-b border-gray-700 bg-purple-900/20">
            <h3 className="text-sm font-bold text-purple-400 mb-3">💾 Save Zone</h3>
            <div className="space-y-2">
              <input
                value={zoneForm.zone_id}
                onChange={(e) => setZoneForm(f => ({ ...f, zone_id: e.target.value }))}
                placeholder="Zone ID (e.g., STACK-A1-1)"
                className="w-full bg-gray-700 border border-gray-600 rounded px-3 py-2 text-sm focus:outline-none focus:border-purple-500"
              />
              <input
                value={zoneForm.zone_name}
                onChange={(e) => setZoneForm(f => ({ ...f, zone_name: e.target.value }))}
                placeholder="Zone Name (optional)"
                className="w-full bg-gray-700 border border-gray-600 rounded px-3 py-2 text-sm focus:outline-none focus:border-purple-500"
              />
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={zoneForm.zone_type}
                  onChange={(e) => setZoneForm(f => ({ ...f, zone_type: e.target.value }))}
                  className="bg-gray-700 border border-gray-600 rounded px-3 py-2 text-sm focus:outline-none focus:border-purple-500"
                >
                  <option value="yard">Yard Block</option>
                  <option value="gate">Gate</option>
                  <option value="berth">Berth</option>
                  <option value="parking">Parking</option>
                  <option value="maintenance">Maintenance</option>
                </select>
                <div className="flex items-center gap-2">
                  <input
                    type="color"
                    value={zoneForm.color}
                    onChange={(e) => setZoneForm(f => ({ ...f, color: e.target.value }))}
                    className="w-8 h-8 rounded cursor-pointer border-0"
                  />
                  <span className="text-xs text-gray-400">{zoneForm.color}</span>
                </div>
              </div>
              <button
                onClick={saveZone}
                disabled={loading || !zoneForm.zone_id}
                className="w-full px-4 py-3 bg-purple-600 hover:bg-purple-700 disabled:opacity-50 disabled:cursor-not-allowed rounded text-sm font-bold transition"
              >
                💾 Save Zone ({draftPoints.length} points)
              </button>
            </div>
          </div>
        )}

        {/* Message */}
        {message.text && (
          <div className={`p-4 border-b border-gray-700 ${
            message.type === 'success' ? 'bg-green-900/30 border-green-700' : 
            message.type === 'error' ? 'bg-red-900/30 border-red-700' :
            'bg-blue-900/30 border-blue-700'
          }`}>
            <p className={`text-sm ${
              message.type === 'success' ? 'text-green-400' : 
              message.type === 'error' ? 'text-red-400' :
              'text-blue-400'
            }`}>
              {message.text}
            </p>
          </div>
        )}

        {/* Lanes List */}
        {lanes.length > 0 && (
          <div className="flex-1 overflow-y-auto p-4">
            <h3 className="text-sm font-bold text-gray-300 mb-2">🛣️ Saved Lanes ({lanes.length})</h3>
            <div className="space-y-2">
              {lanes.map(lane => (
                <div key={lane.lane_id} className="flex items-center justify-between bg-gray-700/50 rounded px-3 py-2 hover:bg-gray-700 transition">
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-medium text-green-400 truncate">{lane.lane_id}</div>
                    <div className="text-xs text-gray-400">{lane.lane_name || lane.lane_type}</div>
                  </div>
                  <button
                    onClick={() => deleteLane(lane.lane_id)}
                    className="ml-2 text-red-400 hover:text-red-300 transition"
                    title="Delete lane"
                  >
                    🗑️
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Zones List */}
        {zones.length > 0 && (
          <div className="flex-1 overflow-y-auto p-4 border-t border-gray-700">
            <h3 className="text-sm font-bold text-gray-300 mb-2">📦 Saved Zones ({zones.length})</h3>
            <div className="space-y-2">
              {zones.map(zone => (
                <div key={zone.zone_id} className="flex items-center justify-between bg-gray-700/50 rounded px-3 py-2 hover:bg-gray-700 transition">
                  <div className="flex items-center gap-2 flex-1 min-w-0">
                    <div className="w-3 h-3 rounded-full flex-shrink-0" style={{ backgroundColor: zone.color }} />
                    <div className="flex-1 min-w-0">
                      <div className="text-sm font-medium text-purple-400 truncate">{zone.zone_id}</div>
                      <div className="text-xs text-gray-400">{zone.zone_name || zone.zone_type}</div>
                    </div>
                  </div>
                  <button
                    onClick={() => deleteZone(zone.zone_id)}
                    className="ml-2 text-red-400 hover:text-red-300 transition flex-shrink-0"
                    title="Delete zone"
                  >
                    🗑️
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Stats */}
        <div className="mt-auto p-4 border-t border-gray-700 bg-gray-850">
          <div className="grid grid-cols-2 gap-4 text-xs">
            <div className="text-center">
              <div className="text-gray-400">Lanes</div>
              <div className="text-2xl font-bold text-green-400">{lanes.length}</div>
            </div>
            <div className="text-center">
              <div className="text-gray-400">Zones</div>
              <div className="text-2xl font-bold text-purple-400">{zones.length}</div>
            </div>
          </div>
        </div>
      </div>

      {/* Map Container */}
      <div className="flex-1 relative">
        <div ref={mapContainer} className="absolute inset-0" style={{ cursor: drawTool !== 'select' ? 'crosshair' : 'grab' }} />
        
        {/* Instructions Overlay */}
        <div className="absolute top-4 left-4 bg-gray-800/95 backdrop-blur-sm border border-gray-700 rounded-lg p-4 max-w-xs">
          <h4 className="text-sm font-bold text-yellow-400 mb-2">📖 How to Draw</h4>
          <ul className="text-xs text-gray-300 space-y-1.5">
            <li className="flex items-start gap-2">
              <span className="text-green-400">1.</span>
              <span>Select <strong>Lane</strong> or <strong>Zone</strong> tool</span>
            </li>
            <li className="flex items-start gap-2">
              <span className="text-green-400">2.</span>
              <span><strong>Left-click</strong> on map to add points</span>
            </li>
            <li className="flex items-start gap-2">
              <span className="text-green-400">3.</span>
              <span><strong>Right-click</strong> to finish drawing</span>
            </li>
            <li className="flex items-start gap-2">
              <span className="text-green-400">4.</span>
              <span>Fill in details and click <strong>Save</strong></span>
            </li>
          </ul>
          {draftPoints.length > 0 && (
            <div className="mt-3 pt-3 border-t border-gray-700">
              <div className="text-xs text-yellow-400">
                ⚡ Drawing in progress: {draftPoints.length} points
              </div>
            </div>
          )}
        </div>

        {/* Loading Indicator */}
        {loading && (
          <div className="absolute inset-0 bg-gray-900/50 flex items-center justify-center">
            <div className="bg-gray-800 rounded-lg p-6 text-center">
              <div className="animate-spin text-3xl mb-2">⏳</div>
              <div className="text-sm text-gray-300">Loading...</div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
