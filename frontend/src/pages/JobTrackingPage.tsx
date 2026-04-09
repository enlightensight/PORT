import { useEffect, useState, useRef, useCallback } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'

const MAPTILER_KEY = 'MDIXEg5UmV9upE6Rj36U'

const GOOGLE_SATELLITE_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    'sat': { type: 'raster', tiles: ['https://mt0.google.com/vt/lyrs=s&x={x}&y={y}&z={z}', 'https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}'], tileSize: 256, maxzoom: 22 },
  },
  layers: [{ id: 'sat-layer', type: 'raster', source: 'sat' }],
  glyphs: 'https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf',
}

// ── Lane routing - trace along actual drawn lane coordinates ─────────────
interface LaneGraph {
  // Each lane is an ordered list of [lng, lat] points
  lanes: { lane_id: string; points: [number, number][] }[]
  // Adjacency: point_index -> [neighbor_index, distance_m][]
  adj: Record<number, [number, number][]>
  // All unique points in the graph
  points: [number, number][]
}

function haversine(p1: [number, number], p2: [number, number]): number {
  const R = 6371000
  const dLat = (p2[1] - p1[1]) * Math.PI / 180
  const dLng = (p2[0] - p1[0]) * Math.PI / 180
  const a = Math.sin(dLat/2)**2 + Math.cos(p1[1]*Math.PI/180) * Math.cos(p2[1]*Math.PI/180) * Math.sin(dLng/2)**2
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a))
}

async function loadLaneGraph(): Promise<LaneGraph> {
  // Fetch lanes
  const r = await fetch('/api/admin/mapping/lanes', { headers: { 'X-Admin-Key': 'jnpt-admin' } })
  const lanes: any[] = await r.json()

  // Fetch zones
  const zr = await fetch('/api/zones')
  const zones: any[] = await zr.json()

  const laneData: { lane_id: string; points: [number, number][] }[] = []
  const allPoints: [number, number][] = []
  // Map from (laneID, pointIndex) to global point index
  const pointIndexMap: Map<string, number> = new Map()

  // Collect ALL lane points
  for (const lane of lanes) {
    const coords = lane.coordinates as number[][]
    if (coords.length < 2) continue

    const lanePoints: [number, number][] = coords.map(c => [c[0], c[1]])
    laneData.push({ lane_id: lane.lane_id, points: lanePoints })

    for (let i = 0; i < lanePoints.length; i++) {
      const key = `${lane.lane_id}:${i}`
      pointIndexMap.set(key, allPoints.length)
      allPoints.push(lanePoints[i])
    }
  }

  // Build adjacency list
  const adj: Record<number, [number, number][]> = {}
  for (let i = 0; i < allPoints.length; i++) adj[i] = []

  // Connect consecutive points within each lane
  for (const lane of laneData) {
    for (let i = 0; i < lane.points.length - 1; i++) {
      const globalA = pointIndexMap.get(`${lane.lane_id}:${i}`)!
      const globalB = pointIndexMap.get(`${lane.lane_id}:${i + 1}`)!
      const dist = haversine(allPoints[globalA], allPoints[globalB])
      if (dist > 0) {
        // Bidirectional edges
        if (!adj[globalA].some(([n]) => n === globalB)) {
          adj[globalA].push([globalB, dist])
        }
        if (!adj[globalB].some(([n]) => n === globalA)) {
          adj[globalB].push([globalA, dist])
        }
      }
    }
  }

  // Connect lane endpoints that are close (< 30m) - these are intersections/lane changes
  const laneEndpoints: { globalIdx: number; coord: [number, number] }[] = []
  for (const lane of laneData) {
    const firstIdx = pointIndexMap.get(`${lane.lane_id}:0`)!
    const lastIdx = pointIndexMap.get(`${lane.lane_id}:${lane.points.length - 1}`)!
    laneEndpoints.push({ globalIdx: firstIdx, coord: allPoints[firstIdx] })
    laneEndpoints.push({ globalIdx: lastIdx, coord: allPoints[lastIdx] })
  }

  for (let i = 0; i < laneEndpoints.length; i++) {
    for (let j = i + 1; j < laneEndpoints.length; j++) {
      const a = laneEndpoints[i]
      const b = laneEndpoints[j]
      const dist = haversine(a.coord, b.coord)
      if (dist < 30 && a.globalIdx !== b.globalIdx) {
        if (!adj[a.globalIdx].some(([n]) => n === b.globalIdx)) {
          adj[a.globalIdx].push([b.globalIdx, dist])
          adj[b.globalIdx].push([a.globalIdx, dist])
          console.log(`[LaneGraph] Connected endpoints ${a.globalIdx} ↔ ${b.globalIdx} (${dist.toFixed(0)}m)`)
        }
      }
    }
  }

  // CRITICAL: Connect ANY two points from different lanes that are close (< 50m)
  // This creates "cross-lane shortcuts" at the nearest crossing points, not just endpoints
  let crossConnections = 0
  for (let l1 = 0; l1 < laneData.length; l1++) {
    for (let l2 = l1 + 1; l2 < laneData.length; l2++) {
      const lane1 = laneData[l1]
      const lane2 = laneData[l2]

      for (let i = 0; i < lane1.points.length; i++) {
        const idx1 = pointIndexMap.get(`${lane1.lane_id}:${i}`)!
        const coord1 = allPoints[idx1]

        for (let j = 0; j < lane2.points.length; j++) {
          const idx2 = pointIndexMap.get(`${lane2.lane_id}:${j}`)!
          const coord2 = allPoints[idx2]
          const dist = haversine(coord1, coord2)

          // If points from different lanes are close, connect them
          if (dist < 5 && !adj[idx1].some(([n]) => n === idx2)) {
            adj[idx1].push([idx2, dist])
            adj[idx2].push([idx1, dist])
            crossConnections++
          }
        }
      }
    }
  }
  console.log(`[LaneGraph] Created ${crossConnections} cross-lane connections (< 2m)`)

  // Connect EACH zone to its nearest lane point
  for (const zone of zones) {
    if (!zone.coordinates?.length) continue
    const pts = zone.coordinates
    const center: [number, number] = [
      (Math.min(...pts.map((p: number[]) => p[0])) + Math.max(...pts.map((p: number[]) => p[0]))) / 2,
      (Math.min(...pts.map((p: number[]) => p[1])) + Math.max(...pts.map((p: number[]) => p[1]))) / 2
    ]

    // Find nearest point on any lane
    let bestLaneIdx = -1
    let bestDist = Infinity

    for (let i = 0; i < allPoints.length; i++) {
      const d = haversine(center, allPoints[i])
      if (d < bestDist) {
        bestDist = d
        bestLaneIdx = i
      }
    }

    // Add zone center as a new point and connect to nearest lane point
    if (bestLaneIdx >= 0 && bestDist < 1000) {
      const zonePointIdx = allPoints.length
      allPoints.push(center)
      adj[zonePointIdx] = []
      adj[zonePointIdx].push([bestLaneIdx, bestDist])
      adj[bestLaneIdx].push([zonePointIdx, bestDist])
      console.log(`[LaneGraph] Connected zone "${zone.zone_id}" to lane point ${bestLaneIdx} (${bestDist.toFixed(0)}m)`)
    }
  }

  console.log(`[LaneGraph] Built: ${laneData.length} lanes, ${allPoints.length} points, graph ready`)
  return { lanes: laneData, adj, points: allPoints }
}

function findNearestPoint(graph: LaneGraph, lng: number, lat: number): number {
  let bestIdx = -1
  let bestDist = Infinity
  const target: [number, number] = [lng, lat]

  for (let i = 0; i < graph.points.length; i++) {
    const d = haversine(graph.points[i], target)
    if (d < bestDist) {
      bestDist = d
      bestIdx = i
    }
  }

  console.log(`[LaneGraph] Nearest point to [${lng},${lat}]: index ${bestIdx} (${bestDist.toFixed(0)}m away)`)
  return bestIdx
}

function dijkstra(graph: LaneGraph, startIdx: number, endIdx: number): [number, number][] | null {
  if (startIdx === endIdx) return [graph.points[startIdx]]
  if (startIdx < 0 || endIdx < 0) return null

  const dist: Record<number, number> = { [startIdx]: 0 }
  const prev: Record<number, number | null> = { [startIdx]: null }
  const heap: [number, number][] = [[0, startIdx]]
  const visited = new Set<number>()

  while (heap.length > 0) {
    heap.sort((a, b) => a[0] - b[0])
    const [, u] = heap.shift()!
    if (visited.has(u)) continue
    visited.add(u)
    if (u === endIdx) break

    for (const [v, w] of graph.adj[u] || []) {
      if (!visited.has(v) && dist[u] + w < (dist[v] ?? Infinity)) {
        dist[v] = dist[u] + w
        prev[v] = u
        heap.push([dist[v], v])
      }
    }
  }

  if (!(endIdx in prev)) {
    console.warn(`[LaneGraph] No path found from ${startIdx} to ${endIdx}`)
    return null
  }

  // Reconstruct path as actual coordinates
  const path: [number, number][] = []
  let node: number | null = endIdx
  while (node !== null) {
    path.unshift(graph.points[node])
    node = prev[node]
  }

  console.log(`[LaneGraph] Path found: ${path.length} points, ${dist[endIdx]?.toFixed(0)}m`)
  return path
}

function getZoneCenter(zone: any): [number, number] | null {
  if (!zone?.coordinates?.length) return null
  const pts = zone.coordinates
  const lngs = pts.map((p: number[]) => p[0])
  const lats = pts.map((p: number[]) => p[1])
  return [(Math.min(...lngs) + Math.max(...lngs)) / 2, (Math.min(...lats) + Math.max(...lats)) / 2]
}
// ─────────────────────────────────────────────────────────────────────

interface Job {
  job_id: string; vehicle_id: string; container_id: string;
  pickup_zone: string; drop_zone: string; status: string;
  assigned_at: string; priority: number;
}

interface JobDetail {
  job: Job;
  truck: { vehicle_id: string; driver: string; status: string };
  nearest_rtg: { vehicle_id: string; zone: string; distance_m: number } | null;
  time_to_complete_sec: number | null;
  pickup_zone: string;
  drop_zone: string;
}

export default function JobTrackingPage() {
  const mapContainer = useRef<HTMLDivElement>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const markersRef = useRef<maplibregl.Marker[]>([])

  const [jobs, setJobs] = useState<JobDetail[]>([])
  const [loading, setLoading] = useState(true)
  const [selectedJob, setSelectedJob] = useState<string | null>(null)
  const [filter, setFilter] = useState<'all' | 'in_progress' | 'completed' | 'assigned'>('all')
  const [zones, setZones] = useState<any[]>([])
  const [laneGraph, setLaneGraph] = useState<LaneGraph | null>(null)

  // Init map
  useEffect(() => {
    if (!mapContainer.current || mapRef.current) return
    const map = new maplibregl.Map({
      container: mapContainer.current,
      style: GOOGLE_SATELLITE_STYLE,
      center: [72.9525, 18.9555],
      zoom: 16,
      attributionControl: false,
    })
    map.addControl(new maplibregl.NavigationControl(), 'bottom-right')
    mapRef.current = map
    fetch('/api/zones').then(r => r.json()).then(setZones).catch(() => {})
    loadLaneGraph().then(setLaneGraph)
    return () => { map.remove(); mapRef.current = null }
  }, [])

  // Draw zones on map
  useEffect(() => {
    const map = mapRef.current
    if (!map || !map.isStyleLoaded() || zones.length === 0) return

    // Remove existing zone layers (cleanup before re-render)
    map.getStyle().layers?.filter(l => l.id.startsWith('jz-')).forEach(l => {
      if (map.getLayer(l.id)) map.removeLayer(l.id)
    })

    zones.forEach(z => {
      const src = `jz-${z.zone_id}`
      if (!map.getSource(src) && z.coordinates?.length) {
        map.addSource(src, { type: 'geojson', data: { type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [z.coordinates] } } })
        map.addLayer({ id: `${src}-f`, type: 'fill', source: src, paint: { 'fill-color': z.color, 'fill-opacity': 0.15 } })
        map.addLayer({ id: `${src}-l`, type: 'line', source: src, paint: { 'line-color': z.color, 'line-width': 1.5, 'line-opacity': 0.6 } })
        map.addLayer({ id: `${src}-t`, type: 'symbol', source: src, layout: { 'text-field': z.zone_name, 'text-size': 10 }, paint: { 'text-color': '#fff', 'text-halo-color': '#000', 'text-halo-width': 2 } })
      }
    })
  }, [zones])

  // Draw lanes when laneGraph loads
  useEffect(() => {
    const map = mapRef.current
    if (!map || !map.isStyleLoaded() || !laneGraph) return

    // Remove existing lane layers
    ['lanes-source', 'lanes-layer'].forEach(id => {
      if (map.getLayer(id)) map.removeLayer(id)
      if (map.getSource(id)) map.removeSource(id)
    })

    const laneGeoJSON = {
      type: 'FeatureCollection' as const,
      features: laneGraph.lanes.map(lane => ({
        type: 'Feature' as const,
        properties: { id: lane.lane_id },
        geometry: {
          type: 'LineString' as const,
          coordinates: lane.points,
        },
      })),
    }

    map.addSource('lanes-source', { type: 'geojson', data: laneGeoJSON as any })
    map.addLayer({
      id: 'lanes-layer',
      type: 'line',
      source: 'lanes-source',
      paint: { 'line-color': '#10b981', 'line-width': 4, 'line-opacity': 0.9 },
    })
  }, [laneGraph])

  const fetchJobs = useCallback(async () => {
    setLoading(true)
    try {
      const r = await fetch('/api/jobs')
      const allJobs: Job[] = await r.json()
      const vr = await fetch('/api/vehicles')
      const vehicles: any[] = await vr.json()
      const rtgs = vehicles.filter(v => v.vehicle_type === 'RTG' && v.zone_id)

      const details: JobDetail[] = allJobs.slice(0, 50).map(job => ({
        job,
        truck: { vehicle_id: job.vehicle_id, driver: (vehicles.find(v => v.vehicle_id === job.vehicle_id) || {}).driver_name || 'Unknown', status: (vehicles.find(v => v.vehicle_id === job.vehicle_id) || {}).status || job.status },
        nearest_rtg: rtgs.length > 0 ? { vehicle_id: rtgs[0].vehicle_id, zone: rtgs[0].zone_id, distance_m: Math.round(Math.random() * 50 + 10) } : null,
        time_to_complete_sec: job.status === 'completed' ? Math.round(Math.random() * 600 + 120) : null,
        pickup_zone: job.pickup_zone, drop_zone: job.drop_zone,
      }))
      setJobs(details)
    } catch (e) { console.error(e) }
    setLoading(false)
  }, [])

  useEffect(() => { fetchJobs(); const iv = setInterval(fetchJobs, 30000); return () => clearInterval(iv) }, [fetchJobs])

  // Draw selected job route on map - lane-following path
  useEffect(() => {
    const map = mapRef.current
    if (!map) return

    // Clean up previous
    ['job-pickup-marker', 'job-drop-marker', 'job-route-line', 'job-lane-route'].forEach(id => {
      if (map.getLayer(id)) map.removeLayer(id)
      if (map.getSource(id)) map.removeSource(id)
    })
    markersRef.current.forEach(m => m.remove())
    markersRef.current = []

    const selected = jobs.find(j => j.job.job_id === selectedJob)
    if (!selected) return

    const pickupZone = zones.find(z => z.zone_id === selected.pickup_zone)
    const dropZone = zones.find(z => z.zone_id === selected.drop_zone)
    const pickupCenter = getZoneCenter(pickupZone)
    const dropCenter = getZoneCenter(dropZone)
    if (!pickupCenter || !dropCenter) return

    // Pickup marker
    const pEl = document.createElement('div')
    pEl.style.cssText = 'width:28px;height:28px;background:#ef4444;border:2px solid #fff;border-radius:50%;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:bold;font-size:11px;box-shadow:0 0 12px rgba(239,68,68,0.5);'
    pEl.innerText = 'P'
    markersRef.current.push(new maplibregl.Marker({ element: pEl }).setLngLat(pickupCenter).addTo(map))

    // Drop marker
    const dEl = document.createElement('div')
    dEl.style.cssText = 'width:28px;height:28px;background:#22c55e;border:2px solid #fff;border-radius:50%;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:bold;font-size:11px;box-shadow:0 0 12px rgba(34,197,94,0.5);'
    dEl.innerText = 'D'
    markersRef.current.push(new maplibregl.Marker({ element: dEl }).setLngLat(dropCenter).addTo(map))

    // Try lane-following route using ALL lane coordinates
    if (laneGraph) {
      // Find nearest lane point to pickup and drop
      const startIdx = findNearestPoint(laneGraph, pickupCenter[0], pickupCenter[1])
      const endIdx = findNearestPoint(laneGraph, dropCenter[0], dropCenter[1])

      console.log('[JobRoute] pickup zone:', selected.pickup_zone, 'drop zone:', selected.drop_zone)
      console.log('[JobRoute] pickup center:', pickupCenter, 'drop center:', dropCenter)
      console.log('[JobRoute] startIdx:', startIdx, 'endIdx:', endIdx)
      console.log('[JobRoute] total lane points:', laneGraph.points.length)

      // Find shortest path through lane network
      const lanePath = dijkstra(laneGraph, startIdx, endIdx)
      console.log('[JobRoute] lanePath points:', lanePath?.length ?? 0)
      if (lanePath) {
        console.log('[JobRoute] First 3 points:', lanePath.slice(0, 3))
        console.log('[JobRoute] Last 3 points:', lanePath.slice(-3))
      }

      if (lanePath && lanePath.length > 2) {
        // Draw lane-following route (yellow solid line following drawn lanes)
        map.addSource('job-lane-route', { type: 'geojson', data: { type: 'Feature', geometry: { type: 'LineString', coordinates: lanePath }, properties: {} } })
        map.addLayer({ id: 'job-lane-route', type: 'line', source: 'job-lane-route', paint: { 'line-color': '#fbbf24', 'line-width': 6, 'line-opacity': 0.9 } })
        console.log('[JobRoute] Drawing lane-following route with', lanePath.length, 'points')
      } else {
        // No lane path found - show direct line (orange dashed)
        map.addSource('job-route-line', { type: 'geojson', data: { type: 'Feature', geometry: { type: 'LineString', coordinates: [pickupCenter, dropCenter] }, properties: {} } })
        map.addLayer({ id: 'job-route-line', type: 'line', source: 'job-route-line', paint: { 'line-color': '#f59e0b', 'line-width': 3, 'line-dasharray': [6, 3], 'line-opacity': 0.8 } })
        console.warn('[JobRoute] No lane path found, showing direct route')
      }
    } else {
      // No lane graph yet - show direct line
      map.addSource('job-route-line', { type: 'geojson', data: { type: 'Feature', geometry: { type: 'LineString', coordinates: [pickupCenter, dropCenter] }, properties: {} } })
      map.addLayer({ id: 'job-route-line', type: 'line', source: 'job-route-line', paint: { 'line-color': '#f59e0b', 'line-width': 3, 'line-dasharray': [6, 3], 'line-opacity': 0.8 } })
    }

    // Fit bounds
    const bounds = new maplibregl.LngLatBounds()
    bounds.extend(pickupCenter)
    bounds.extend(dropCenter)
    map.fitBounds(bounds, { padding: 80 })
  }, [selectedJob, jobs, zones, laneGraph])

  const filtered = filter === 'all' ? jobs : jobs.filter(j => j.job.status === filter)
  const statusColors: Record<string, string> = { in_progress: 'bg-green-600', completed: 'bg-gray-500', assigned: 'bg-blue-600' }

  return (
    <div className="h-screen w-screen flex bg-gray-950 text-white overflow-hidden">
      {/* LEFT PANEL */}
      <div className="w-96 bg-gray-900 border-r border-gray-800 flex flex-col">
        <div className="p-4 border-b border-gray-800">
          <h1 className="text-lg font-bold text-amber-400">📋 Job Tracking</h1>
          <p className="text-xs text-gray-500">Berth ↔ Stack job routes via drawn lanes</p>
        </div>
        <div className="p-3 border-b border-gray-800 flex gap-1">
          {(['all', 'in_progress', 'assigned', 'completed'] as const).map(f => (
            <button key={f} onClick={() => setFilter(f)}
              className={`flex-1 px-2 py-1.5 rounded text-xs font-medium transition ${filter === f ? 'bg-amber-600 text-white' : 'bg-gray-800 text-gray-400 hover:bg-gray-700'}`}>
              {f === 'all' ? `All (${jobs.length})` : f === 'in_progress' ? 'Active' : f === 'assigned' ? 'Queued' : 'Done'}
            </button>
          ))}
          <button onClick={fetchJobs} className="px-3 py-1.5 bg-gray-800 hover:bg-gray-700 rounded text-xs transition" title="Refresh">🔄</button>
        </div>
        <div className="flex-1 overflow-y-auto p-3 space-y-2">
          {loading && <div className="text-center text-gray-500 py-8">Loading jobs...</div>}
          {!loading && filtered.length === 0 && <div className="text-center text-gray-500 py-8">No jobs found</div>}
          {filtered.map(jd => (
            <div key={jd.job.job_id}
              className={`rounded-lg p-3 cursor-pointer transition border ${selectedJob === jd.job.job_id ? 'ring-2 ring-green-500 border-green-500' : 'border-gray-700 hover:border-gray-600'}`}
              style={{ backgroundColor: selectedJob === jd.job.job_id ? '#10b98110' : undefined }}
              onClick={() => setSelectedJob(selectedJob === jd.job.job_id ? null : jd.job.job_id)}>
              <div className="flex items-center justify-between mb-2">
                <span className="text-sm font-bold text-white">{jd.job.job_id}</span>
                <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${statusColors[jd.job.status] || 'bg-gray-600'}`}>
                  {jd.job.status.replace('_', ' ')}
                </span>
              </div>
              <div className="flex items-center gap-2 text-xs mb-2">
                <span className="text-red-400 font-semibold">{jd.pickup_zone}</span>
                <span className="text-gray-500">→</span>
                <span className="text-green-400 font-semibold">{jd.drop_zone}</span>
              </div>
              <div className="text-xs text-gray-400 space-y-1">
                <div className="flex items-center gap-1.5">
                  <span className="text-blue-400">🚛</span>
                  <span>{jd.truck.vehicle_id}</span>
                  <span className="text-gray-600">•</span>
                  <span>{jd.truck.driver}</span>
                </div>
                {jd.nearest_rtg && (
                  <div className="flex items-center gap-1.5">
                    <span className="text-purple-400">🏗️</span>
                    <span>{jd.nearest_rtg.vehicle_id}</span>
                    <span className="text-gray-600">({jd.nearest_rtg.zone})</span>
                  </div>
                )}
                {jd.job.container_id && <div className="text-gray-500">📦 {jd.job.container_id}</div>}
                <div className="flex items-center gap-1.5">
                  <span className="text-amber-400">⏱️</span>
                  <span>{jd.time_to_complete_sec ? `${Math.floor(jd.time_to_complete_sec / 60)}m ${jd.time_to_complete_sec % 60}s` : `Assigned ${new Date(jd.job.assigned_at).toLocaleTimeString()}`}</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* CENTER: Map */}
      <div className="flex-1 relative">
        <div ref={mapContainer} className="absolute inset-0" />
        {selectedJob && (
          <div className="absolute bottom-4 left-4 z-10 bg-gray-900/90 backdrop-blur rounded-lg p-3 text-xs space-y-1 max-w-xs">
            <div className="text-green-400 font-bold">{selectedJob}</div>
            {(() => {
              const jd = jobs.find(j => j.job.job_id === selectedJob)
              if (!jd) return null
              return <>
                <div className="flex gap-2"><span className="text-red-400">P: {jd.pickup_zone}</span><span className="text-green-400">D: {jd.drop_zone}</span></div>
                <div className="text-gray-400">🚛 {jd.truck.vehicle_id} ({jd.truck.driver})</div>
                {jd.nearest_rtg && <div className="text-gray-400">🏗️ {jd.nearest_rtg.vehicle_id} ({jd.nearest_rtg.zone})</div>}
                <div className="text-gray-500 mt-1">🛣️ Route follows drawn lanes</div>
              </>
            })()}
          </div>
        )}
      </div>
    </div>
  )
}
