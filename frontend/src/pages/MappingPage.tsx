import { useEffect, useMemo, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'
import type { Vehicle, Zone } from '../types'

type DrawMode = 'idle' | 'lane' | 'grid'

type LaneRecord = {
  lane_id: string
  lane_name: string | null
  lane_type: string
  one_way: boolean
  speed_limit_kmh: number | null
  coordinates: [number, number][]
}

type GridRecord = {
  grid_cell_id: string
  zone_id: string | null
  block_code: string | null
  row_code: string | null
  bay_code: string | null
  coordinates: [number, number][]
}

type SnapQuality = {
  lookback_minutes: number
  total_points: number
  matched_points: number
  match_ratio: number
  avg_lane_distance_m: number | null
  p50_lane_distance_m: number | null
  p90_lane_distance_m: number | null
  within_10m: number
  within_10m_ratio: number
}

const MAPTILER_KEY = 'MDIXEg5UmV9upE6Rj36U'
const PORT_CENTER: [number, number] = [72.9525, 18.9555]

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
  layers: [{ id: 'google-satellite-layer', type: 'raster', source: 'google-satellite', minzoom: 0, maxzoom: 22 }],
}

const MAP_STYLES: Record<string, { label: string; style: string | maplibregl.StyleSpecification }> = {
  satellite: { label: 'Satellite', style: GOOGLE_SATELLITE_STYLE },
  streets: { label: 'Streets', style: `https://api.maptiler.com/maps/streets-v2-dark/style.json?key=${MAPTILER_KEY}` },
}

function toFeatureCollection(features: object[]) {
  return { type: 'FeatureCollection', features }
}

export default function MappingPage() {
  const mapContainer = useRef<HTMLDivElement>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)

  const [adminKeyInput, setAdminKeyInput] = useState('')
  const [adminKey, setAdminKey] = useState<string>(() => sessionStorage.getItem('mapping_admin_key') || '')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [styleKey, setStyleKey] = useState('satellite')
  const [drawMode, setDrawMode] = useState<DrawMode>('idle')
  const [draftPoints, setDraftPoints] = useState<[number, number][]>([])
  const [zones, setZones] = useState<Zone[]>([])
  const [vehicles, setVehicles] = useState<Vehicle[]>([])
  const [lanes, setLanes] = useState<LaneRecord[]>([])
  const [gridCells, setGridCells] = useState<GridRecord[]>([])
  const [traceCoords, setTraceCoords] = useState<[number, number][]>([])
  const [snapQuality, setSnapQuality] = useState<SnapQuality | null>(null)

  const [laneForm, setLaneForm] = useState({
    lane_id: '',
    lane_name: '',
    lane_type: 'road',
    one_way: false,
    speed_limit_kmh: '20',
  })
  const [gridForm, setGridForm] = useState({
    grid_cell_id: '',
    zone_id: '',
    block_code: '',
    row_code: '',
    bay_code: '',
  })
  const [traceForm, setTraceForm] = useState({
    vehicle_id: '',
    lookback_minutes: '30',
    min_speed_kmh: '2',
    simplify_m: '4',
    smooth_window: '3',
  })
  const [autoGridForm, setAutoGridForm] = useState({
    zone_id: '',
    block_code: 'A',
    rows: '8',
    bays: '20',
  })

  useEffect(() => {
    fetch('/api/zones')
      .then((r) => r.json())
      .then((data) => setZones(data))
      .catch(() => {})
    fetch('/api/vehicles')
      .then((r) => r.json())
      .then((data) => {
        setVehicles(data)
        if (!traceForm.vehicle_id && data.length > 0) {
          setTraceForm((f) => ({ ...f, vehicle_id: data[0].vehicle_id }))
        }
      })
      .catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
    const res = await fetch(url, {
      ...init,
      headers: {
        ...(init?.headers || {}),
        'X-Admin-Key': adminKey,
      },
    })
    const body = await res.text()
    if (!res.ok) {
      let detail = body
      try {
        const parsed = JSON.parse(body)
        detail = parsed?.detail || body
      } catch {}
      throw new Error(detail || `Request failed (${res.status})`)
    }
    return body ? (JSON.parse(body) as T) : ({} as T)
  }

  async function loadMappingData() {
    if (!adminKey) return
    try {
      const [laneData, gridData, quality] = await Promise.all([
        requestJson<LaneRecord[]>('/api/admin/mapping/lanes'),
        requestJson<GridRecord[]>('/api/admin/mapping/grid-cells'),
        requestJson<SnapQuality>(`/api/admin/mapping/snap-quality?lookback_minutes=${Number(traceForm.lookback_minutes || 30)}`),
      ])
      setLanes(laneData)
      setGridCells(gridData)
      setSnapQuality(quality)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load mapping data')
    }
  }

  useEffect(() => {
    loadMappingData()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [adminKey])

  useEffect(() => {
    if (!mapContainer.current || mapRef.current) return
    const map = new maplibregl.Map({
      container: mapContainer.current,
      style: MAP_STYLES[styleKey].style,
      center: PORT_CENTER,
      zoom: 16,
      attributionControl: false,
    })
    map.addControl(new maplibregl.NavigationControl(), 'bottom-right')
    map.doubleClickZoom.disable()
    map.on('click', (e) => {
      if (drawMode === 'idle') return
      setDraftPoints((prev) => [...prev, [e.lngLat.lng, e.lngLat.lat]])
    })
    mapRef.current = map
    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [drawMode, styleKey])

  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    const center = map.getCenter()
    const zoom = map.getZoom()
    map.setStyle(MAP_STYLES[styleKey].style)
    map.once('styledata', () => {
      map.setCenter(center)
      map.setZoom(zoom)
    })
  }, [styleKey])

  const laneFeatures = useMemo(
    () =>
      lanes.map((l) => ({
        type: 'Feature',
        properties: { id: l.lane_id, lane_name: l.lane_name || l.lane_id },
        geometry: { type: 'LineString', coordinates: l.coordinates },
      })),
    [lanes],
  )

  const gridFeatures = useMemo(
    () =>
      gridCells.map((g) => ({
        type: 'Feature',
        properties: { id: g.grid_cell_id, zone: g.zone_id || '' },
        geometry: {
          type: 'Polygon',
          coordinates: [
            g.coordinates.length > 0 &&
            (g.coordinates[0][0] !== g.coordinates[g.coordinates.length - 1][0] ||
              g.coordinates[0][1] !== g.coordinates[g.coordinates.length - 1][1])
              ? [...g.coordinates, g.coordinates[0]]
              : g.coordinates,
          ],
        },
      })),
    [gridCells],
  )

  const draftFeatures = useMemo(() => {
    if (draftPoints.length === 0) return []
    if (drawMode === 'lane') {
      return [
        {
          type: 'Feature',
          properties: { id: 'draft-lane' },
          geometry: { type: 'LineString', coordinates: draftPoints },
        },
      ]
    }
    return [
      {
        type: 'Feature',
        properties: { id: 'draft-grid' },
        geometry: {
          type: 'Polygon',
          coordinates: [draftPoints.length > 2 ? [...draftPoints, draftPoints[0]] : draftPoints],
        },
      },
    ]
  }, [draftPoints, drawMode])

  const traceFeatures = useMemo(() => {
    if (traceCoords.length < 2) return []
    return [
      {
        type: 'Feature',
        properties: { id: 'trace' },
        geometry: { type: 'LineString', coordinates: traceCoords },
      },
    ]
  }, [traceCoords])

  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    const apply = () => {
      if (!map.isStyleLoaded()) {
        map.once('styledata', apply)
        return
      }
      const ensure = (
        sourceId: string,
        data: object,
        layerId: string,
        layerDef: maplibregl.LayerSpecification,
      ) => {
        const src = map.getSource(sourceId) as maplibregl.GeoJSONSource | undefined
        if (src) {
          src.setData(data as GeoJSON.FeatureCollection)
        } else {
          map.addSource(sourceId, { type: 'geojson', data: data as GeoJSON.FeatureCollection })
        }
        if (!map.getLayer(layerId)) map.addLayer(layerDef)
      }

      ensure('mapping-lanes', toFeatureCollection(laneFeatures), 'mapping-lanes-line', {
        id: 'mapping-lanes-line',
        type: 'line',
        source: 'mapping-lanes',
        paint: { 'line-color': '#22c55e', 'line-width': 2.5, 'line-opacity': 0.95 },
      })
      ensure('mapping-grid', toFeatureCollection(gridFeatures), 'mapping-grid-fill', {
        id: 'mapping-grid-fill',
        type: 'fill',
        source: 'mapping-grid',
        paint: { 'fill-color': '#3b82f6', 'fill-opacity': 0.22 },
      })
      if (!map.getLayer('mapping-grid-outline')) {
        map.addLayer({
          id: 'mapping-grid-outline',
          type: 'line',
          source: 'mapping-grid',
          paint: { 'line-color': '#60a5fa', 'line-width': 1.4, 'line-opacity': 0.9 },
        })
      }
      ensure('mapping-draft', toFeatureCollection(draftFeatures), 'mapping-draft-shape', {
        id: 'mapping-draft-shape',
        type: 'line',
        source: 'mapping-draft',
        paint: { 'line-color': '#f59e0b', 'line-width': 3, 'line-opacity': 0.95 },
      })
      if (!map.getLayer('mapping-draft-fill')) {
        map.addLayer({
          id: 'mapping-draft-fill',
          type: 'fill',
          source: 'mapping-draft',
          paint: { 'fill-color': '#f59e0b', 'fill-opacity': 0.25 },
        })
      }
      ensure('mapping-trace', toFeatureCollection(traceFeatures), 'mapping-trace-line', {
        id: 'mapping-trace-line',
        type: 'line',
        source: 'mapping-trace',
        paint: { 'line-color': '#ef4444', 'line-width': 2.3, 'line-opacity': 0.95 },
      })
    }
    apply()
  }, [laneFeatures, gridFeatures, draftFeatures, traceFeatures])

  function beginMode(mode: DrawMode) {
    setDrawMode(mode)
    setDraftPoints([])
    setNotice(null)
    setError(null)
  }

  function applyAdminKey() {
    if (!adminKeyInput.trim()) return
    sessionStorage.setItem('mapping_admin_key', adminKeyInput.trim())
    setAdminKey(adminKeyInput.trim())
    setNotice('Admin key applied.')
    setError(null)
  }

  async function saveLane() {
    if (draftPoints.length < 2) {
      setError('Lane needs at least 2 points.')
      return
    }
    if (!laneForm.lane_id.trim()) {
      setError('Lane ID is required.')
      return
    }
    try {
      await requestJson('/api/admin/mapping/lanes', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          lane_id: laneForm.lane_id.trim(),
          lane_name: laneForm.lane_name.trim() || null,
          lane_type: laneForm.lane_type.trim() || 'road',
          one_way: laneForm.one_way,
          speed_limit_kmh: Number(laneForm.speed_limit_kmh || 20),
          coordinates: draftPoints,
        }),
      })
      setNotice(`Lane ${laneForm.lane_id.trim()} saved.`)
      setDraftPoints([])
      setDrawMode('idle')
      await loadMappingData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save lane')
    }
  }

  async function saveGrid() {
    if (draftPoints.length < 3) {
      setError('Grid needs at least 3 points.')
      return
    }
    if (!gridForm.grid_cell_id.trim()) {
      setError('Grid Cell ID is required.')
      return
    }
    try {
      await requestJson('/api/admin/mapping/grid-cells', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          grid_cell_id: gridForm.grid_cell_id.trim(),
          zone_id: gridForm.zone_id || null,
          block_code: gridForm.block_code.trim() || null,
          row_code: gridForm.row_code.trim() || null,
          bay_code: gridForm.bay_code.trim() || null,
          coordinates: draftPoints,
        }),
      })
      setNotice(`Grid cell ${gridForm.grid_cell_id.trim()} saved.`)
      setDraftPoints([])
      setDrawMode('idle')
      await loadMappingData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save grid')
    }
  }

  async function removeLane(laneId: string) {
    try {
      await requestJson(`/api/admin/mapping/lanes/${laneId}`, { method: 'DELETE' })
      setNotice(`Lane ${laneId} deleted.`)
      await loadMappingData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete lane')
    }
  }

  async function removeGrid(gridCellId: string) {
    try {
      await requestJson(`/api/admin/mapping/grid-cells/${gridCellId}`, { method: 'DELETE' })
      setNotice(`Grid ${gridCellId} deleted.`)
      await loadMappingData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete grid')
    }
  }

  async function loadVehicleTrace() {
    if (!traceForm.vehicle_id) {
      setError('Select vehicle for trace loading.')
      return
    }
    try {
      const data = await requestJson<{ count: number; coordinates: [number, number][] }>(
        `/api/admin/mapping/trace/${encodeURIComponent(traceForm.vehicle_id)}?lookback_minutes=${Number(traceForm.lookback_minutes || 30)}&min_speed_kmh=${Number(traceForm.min_speed_kmh || 2)}`,
      )
      setTraceCoords(data.coordinates)
      setNotice(`Loaded ${data.count} trace points for ${traceForm.vehicle_id}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load trace')
    }
  }

  function useTraceAsDraft() {
    if (traceCoords.length < 2) {
      setError('Load a trace first.')
      return
    }
    setDrawMode('lane')
    setDraftPoints(traceCoords)
    setNotice(`Trace copied into lane draft (${traceCoords.length} points).`)
    setError(null)
  }

  async function saveLaneFromTrace() {
    if (!laneForm.lane_id.trim()) {
      setError('Lane ID is required before saving from trace.')
      return
    }
    if (!traceForm.vehicle_id) {
      setError('Select source vehicle.')
      return
    }
    try {
      const payload = await requestJson<{ source_points: number; saved_points: number }>('/api/admin/mapping/lanes/from-trace', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          lane_id: laneForm.lane_id.trim(),
          lane_name: laneForm.lane_name.trim() || null,
          lane_type: laneForm.lane_type.trim() || 'road',
          one_way: laneForm.one_way,
          speed_limit_kmh: Number(laneForm.speed_limit_kmh || 20),
          vehicle_id: traceForm.vehicle_id,
          lookback_minutes: Number(traceForm.lookback_minutes || 30),
          min_speed_kmh: Number(traceForm.min_speed_kmh || 2),
          simplify_m: Number(traceForm.simplify_m || 4),
          smooth_window: Number(traceForm.smooth_window || 3),
        }),
      })
      setNotice(
        `Lane saved from trace (${payload.saved_points} kept from ${payload.source_points} source points).`,
      )
      await loadMappingData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save lane from trace')
    }
  }

  async function generateGridCells() {
    if (!autoGridForm.zone_id) {
      setError('Select a zone for auto grid generation.')
      return
    }
    try {
      const payload = await requestJson<{ generated_count: number; zone_id: string; block_code: string }>(
        '/api/admin/mapping/grid-cells/generate',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            zone_id: autoGridForm.zone_id,
            block_code: autoGridForm.block_code || 'A',
            rows: Number(autoGridForm.rows || 8),
            bays: Number(autoGridForm.bays || 20),
            clear_existing_block: true,
          }),
        },
      )
      setNotice(
        `Generated ${payload.generated_count} cells for ${payload.zone_id} block ${payload.block_code}.`,
      )
      await loadMappingData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to auto-generate grid')
    }
  }

  return (
    <div className="h-full w-full bg-port-bg text-gray-200 flex">
      <div className="w-[380px] border-r border-port-border bg-port-panel/90 p-3 overflow-auto">
        <h2 className="text-sm font-semibold text-white mb-2">Port Mapping</h2>
        <p className="text-[11px] text-gray-500 mb-3">
          Build accurate lane and grid mapping over satellite imagery, then refine using actual truck trace data.
        </p>

        <label className="block text-xs text-gray-400 mb-1">Admin mapping key</label>
        <div className="flex gap-2 mb-3">
          <input
            type="password"
            value={adminKeyInput}
            onChange={(e) => setAdminKeyInput(e.target.value)}
            className="flex-1 bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
            placeholder="Enter X-Admin-Key"
          />
          <button onClick={applyAdminKey} className="px-2 py-1 text-xs bg-port-accent rounded text-white">
            Apply
          </button>
        </div>

        <div className="mb-3 border border-port-border rounded p-2 space-y-2">
          <div className="text-xs text-gray-300">Trace To Lane</div>
          <select
            value={traceForm.vehicle_id}
            onChange={(e) => setTraceForm((f) => ({ ...f, vehicle_id: e.target.value }))}
            className="w-full bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
          >
            <option value="">Select vehicle</option>
            {vehicles.map((v) => (
              <option key={v.vehicle_id} value={v.vehicle_id}>
                {v.vehicle_id}
              </option>
            ))}
          </select>
          <div className="grid grid-cols-2 gap-2">
            <input
              value={traceForm.lookback_minutes}
              onChange={(e) => setTraceForm((f) => ({ ...f, lookback_minutes: e.target.value }))}
              className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
              placeholder="minutes"
            />
            <input
              value={traceForm.min_speed_kmh}
              onChange={(e) => setTraceForm((f) => ({ ...f, min_speed_kmh: e.target.value }))}
              className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
              placeholder="min speed"
            />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <input
              value={traceForm.simplify_m}
              onChange={(e) => setTraceForm((f) => ({ ...f, simplify_m: e.target.value }))}
              className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
              placeholder="simplify m"
            />
            <input
              value={traceForm.smooth_window}
              onChange={(e) => setTraceForm((f) => ({ ...f, smooth_window: e.target.value }))}
              className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
              placeholder="smooth window"
            />
          </div>
          <div className="flex gap-2">
            <button onClick={loadVehicleTrace} className="px-2 py-1 text-xs rounded bg-red-700/70 text-white">
              Load Trace
            </button>
            <button onClick={useTraceAsDraft} className="px-2 py-1 text-xs rounded bg-orange-700/70 text-white">
              Trace To Draft
            </button>
          </div>
          <div className="text-[11px] text-gray-400">Loaded trace points: {traceCoords.length}</div>
        </div>

        <div className="flex gap-2 mb-3">
          <button onClick={() => beginMode('lane')} className="px-2 py-1 text-xs rounded bg-emerald-700/70">
            Draw Lane
          </button>
          <button onClick={() => beginMode('grid')} className="px-2 py-1 text-xs rounded bg-blue-700/70">
            Draw Grid
          </button>
          <button onClick={() => beginMode('idle')} className="px-2 py-1 text-xs rounded bg-gray-700/80">
            Stop
          </button>
          <button
            onClick={() => setDraftPoints((p) => p.slice(0, p.length - 1))}
            className="px-2 py-1 text-xs rounded bg-gray-700/80"
          >
            Undo Point
          </button>
        </div>

        <div className="text-[11px] text-gray-400 mb-3">
          Mode: <span className="text-white font-semibold">{drawMode}</span> | Draft vertices: {draftPoints.length}
        </div>

        {drawMode === 'lane' && (
          <div className="space-y-2 p-2 border border-port-border rounded mb-3">
            <input
              value={laneForm.lane_id}
              onChange={(e) => setLaneForm((f) => ({ ...f, lane_id: e.target.value }))}
              placeholder="lane_id"
              className="w-full bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
            />
            <input
              value={laneForm.lane_name}
              onChange={(e) => setLaneForm((f) => ({ ...f, lane_name: e.target.value }))}
              placeholder="lane_name"
              className="w-full bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
            />
            <div className="flex gap-2">
              <input
                value={laneForm.lane_type}
                onChange={(e) => setLaneForm((f) => ({ ...f, lane_type: e.target.value }))}
                placeholder="lane_type"
                className="flex-1 bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
              />
              <input
                value={laneForm.speed_limit_kmh}
                onChange={(e) => setLaneForm((f) => ({ ...f, speed_limit_kmh: e.target.value }))}
                placeholder="speed"
                className="w-20 bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
              />
            </div>
            <label className="text-xs flex items-center gap-2">
              <input
                type="checkbox"
                checked={laneForm.one_way}
                onChange={(e) => setLaneForm((f) => ({ ...f, one_way: e.target.checked }))}
              />
              One way
            </label>
            <div className="flex gap-2 flex-wrap">
              <button onClick={saveLane} className="px-2 py-1 text-xs rounded bg-emerald-600 text-white">
                Save Drawn Lane
              </button>
              <button onClick={saveLaneFromTrace} className="px-2 py-1 text-xs rounded bg-red-700/70 text-white">
                Save Lane From Trace
              </button>
              <button onClick={() => setDraftPoints([])} className="px-2 py-1 text-xs rounded bg-gray-700 text-white">
                Clear Draft
              </button>
            </div>
          </div>
        )}

        {drawMode === 'grid' && (
          <div className="space-y-2 p-2 border border-port-border rounded mb-3">
            <input
              value={gridForm.grid_cell_id}
              onChange={(e) => setGridForm((f) => ({ ...f, grid_cell_id: e.target.value }))}
              placeholder="grid_cell_id"
              className="w-full bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
            />
            <select
              value={gridForm.zone_id}
              onChange={(e) => setGridForm((f) => ({ ...f, zone_id: e.target.value }))}
              className="w-full bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
            >
              <option value="">No zone</option>
              {zones.map((z) => (
                <option key={z.zone_id} value={z.zone_id}>
                  {z.zone_id}
                </option>
              ))}
            </select>
            <div className="grid grid-cols-3 gap-2">
              <input
                value={gridForm.block_code}
                onChange={(e) => setGridForm((f) => ({ ...f, block_code: e.target.value }))}
                placeholder="block"
                className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
              />
              <input
                value={gridForm.row_code}
                onChange={(e) => setGridForm((f) => ({ ...f, row_code: e.target.value }))}
                placeholder="row"
                className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
              />
              <input
                value={gridForm.bay_code}
                onChange={(e) => setGridForm((f) => ({ ...f, bay_code: e.target.value }))}
                placeholder="bay"
                className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
              />
            </div>
            <div className="flex gap-2">
              <button onClick={saveGrid} className="px-2 py-1 text-xs rounded bg-blue-600 text-white">
                Save Drawn Grid
              </button>
              <button onClick={() => setDraftPoints([])} className="px-2 py-1 text-xs rounded bg-gray-700 text-white">
                Clear Draft
              </button>
            </div>
          </div>
        )}

        <div className="space-y-2 p-2 border border-port-border rounded mb-3">
          <div className="text-xs text-gray-300">Auto Grid From Zone</div>
          <select
            value={autoGridForm.zone_id}
            onChange={(e) => setAutoGridForm((f) => ({ ...f, zone_id: e.target.value }))}
            className="w-full bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
          >
            <option value="">Select zone</option>
            {zones.map((z) => (
              <option key={z.zone_id} value={z.zone_id}>
                {z.zone_id}
              </option>
            ))}
          </select>
          <div className="grid grid-cols-3 gap-2">
            <input
              value={autoGridForm.block_code}
              onChange={(e) => setAutoGridForm((f) => ({ ...f, block_code: e.target.value }))}
              placeholder="block"
              className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
            />
            <input
              value={autoGridForm.rows}
              onChange={(e) => setAutoGridForm((f) => ({ ...f, rows: e.target.value }))}
              placeholder="rows"
              className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
            />
            <input
              value={autoGridForm.bays}
              onChange={(e) => setAutoGridForm((f) => ({ ...f, bays: e.target.value }))}
              placeholder="bays"
              className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs"
            />
          </div>
          <button onClick={generateGridCells} className="px-2 py-1 text-xs rounded bg-blue-700/70 text-white">
            Generate Grid Cells
          </button>
        </div>

        {snapQuality && (
          <div className="text-[11px] border border-port-border rounded p-2 mb-3 space-y-1 text-gray-300">
            <div>Snap Quality ({snapQuality.lookback_minutes}m window)</div>
            <div>Points: {snapQuality.total_points}</div>
            <div>Matched: {snapQuality.matched_points} ({(snapQuality.match_ratio * 100).toFixed(1)}%)</div>
            <div>Avg lane dist: {snapQuality.avg_lane_distance_m ? snapQuality.avg_lane_distance_m.toFixed(1) : '-'} m</div>
            <div>P90 lane dist: {snapQuality.p90_lane_distance_m ? snapQuality.p90_lane_distance_m.toFixed(1) : '-'} m</div>
            <div>Within 10m: {(snapQuality.within_10m_ratio * 100).toFixed(1)}%</div>
          </div>
        )}

        {error && <div className="text-xs text-red-400 mb-2">{error}</div>}
        {notice && <div className="text-xs text-emerald-400 mb-2">{notice}</div>}

        <div className="mt-3">
          <div className="text-xs text-gray-400 mb-1">Lanes ({lanes.length})</div>
          <div className="max-h-48 overflow-auto border border-port-border rounded">
            {lanes.map((l) => (
              <div key={l.lane_id} className="flex items-center justify-between px-2 py-1 border-b border-port-border/40">
                <span className="text-[11px] font-mono">{l.lane_id}</span>
                <button onClick={() => removeLane(l.lane_id)} className="text-[11px] text-red-400">
                  Delete
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-3">
          <div className="text-xs text-gray-400 mb-1">Grid Cells ({gridCells.length})</div>
          <div className="max-h-48 overflow-auto border border-port-border rounded">
            {gridCells.map((g) => (
              <div
                key={g.grid_cell_id}
                className="flex items-center justify-between px-2 py-1 border-b border-port-border/40"
              >
                <span className="text-[11px] font-mono">{g.grid_cell_id}</span>
                <button onClick={() => removeGrid(g.grid_cell_id)} className="text-[11px] text-red-400">
                  Delete
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="flex-1 relative">
        <div ref={mapContainer} className="w-full h-full" />
        <div className="absolute top-2 right-2 z-10 flex gap-1 bg-black/60 backdrop-blur rounded-lg p-1">
          {Object.entries(MAP_STYLES).map(([key, { label }]) => (
            <button
              key={key}
              onClick={() => setStyleKey(key)}
              className={`px-2.5 py-1 text-[11px] font-medium rounded transition ${
                styleKey === key ? 'bg-port-accent text-white' : 'text-gray-300 hover:bg-white/10'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
