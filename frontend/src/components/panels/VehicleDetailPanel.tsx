import { useEffect, useState } from 'react'
import { useTrackingStore } from '../../store/useTrackingStore'
import type { TelemetryPoint } from '../../types'

const statusLabels: Record<string, { text: string; color: string }> = {
  moving: { text: 'MOVING', color: 'text-green-400' },
  idle: { text: 'IDLE', color: 'text-yellow-400' },
  offline: { text: 'OFFLINE', color: 'text-gray-400' },
  alert: { text: 'ALERT', color: 'text-red-400' },
}

export default function VehicleDetailPanel() {
  const selectedId = useTrackingStore((s) => s.selectedVehicleId)
  const vehicle = useTrackingStore((s) => (selectedId ? s.vehicles[selectedId] : null))
  const selectVehicle = useTrackingStore((s) => s.selectVehicle)
  const [breadcrumbs, setBreadcrumbs] = useState<TelemetryPoint[]>([])

  useEffect(() => {
    if (!selectedId) return
    fetch(`/api/vehicles/${selectedId}/breadcrumbs?limit=50`)
      .then((r) => r.json())
      .then(setBreadcrumbs)
      .catch(() => {})
  }, [selectedId])

  if (!vehicle || !selectedId) return null

  const status = statusLabels[vehicle.status] || statusLabels.offline
  const job = vehicle.active_job
  const hasMapIntel =
    vehicle.lane_id != null ||
    vehicle.grid_cell_id != null ||
    vehicle.map_confidence != null ||
    vehicle.lane_distance_m != null

  return (
    <div className="absolute top-2 left-2 w-72 bg-port-panel/95 backdrop-blur border border-port-border rounded-lg shadow-xl z-10 overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-3 py-2 border-b border-port-border">
        <div className="flex items-center gap-2">
          <span className="text-sm font-bold">{vehicle.vehicle_id}</span>
          <span className={`text-[10px] font-semibold ${status.color}`}>{status.text}</span>
        </div>
        <button
          onClick={() => selectVehicle(null)}
          className="text-gray-400 hover:text-white text-lg leading-none"
        >
          &times;
        </button>
      </div>

      {/* Details */}
      <div className="px-3 py-2 space-y-2 text-xs">
        <div className="grid grid-cols-2 gap-x-3 gap-y-1">
          <Detail label="Driver" value={vehicle.driver_name || '-'} />
          <Detail label="Type" value={vehicle.vehicle_type} />
          <Detail label="Speed" value={`${vehicle.speed.toFixed(1)} km/h`} />
          <Detail label="Zone" value={vehicle.zone_id || 'Unknown'} />
          <Detail
            label="Heading"
            value={vehicle.heading != null ? `${vehicle.heading.toFixed(0)}\u00B0` : '-'}
          />
          <Detail
            label="Last Update"
            value={vehicle.last_update ? new Date(vehicle.last_update).toLocaleTimeString() : '-'}
          />
        </div>

        {hasMapIntel && (
          <div className="mt-2 p-2 rounded bg-emerald-900/15 border border-emerald-800/40">
            <div className="text-[10px] text-emerald-300 font-semibold mb-1 uppercase tracking-[0.18em]">
              Map Intelligence
            </div>
            <div className="grid grid-cols-2 gap-x-3 gap-y-1">
              <Detail label="Lane" value={vehicle.lane_id || '-'} />
              <Detail label="Grid cell" value={vehicle.grid_cell_id || '-'} />
              <Detail
                label="Confidence"
                value={formatConfidence(vehicle.map_confidence)}
              />
              <Detail
                label="Lane dist."
                value={vehicle.lane_distance_m != null ? `${vehicle.lane_distance_m.toFixed(1)} m` : '-'}
              />
            </div>
          </div>
        )}

        {/* Active Job */}
        {job && (
          <div className="mt-2 p-2 rounded bg-blue-900/30 border border-blue-800/50">
            <div className="text-[10px] text-blue-400 font-semibold mb-1">ACTIVE JOB: {job.job_id}</div>
            <div className="grid grid-cols-2 gap-1">
              <Detail label="Container" value={job.container_id || '-'} />
              <Detail label="Status" value={job.status} />
              <Detail label="Pickup" value={job.pickup_zone} />
              <Detail label="Drop" value={job.drop_zone} />
            </div>
          </div>
        )}

        {/* Breadcrumbs count */}
        <div className="text-[10px] text-gray-500 pt-1 border-t border-port-border">
          {breadcrumbs.length} position records in trail
        </div>
      </div>
    </div>
  )
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <span className="text-gray-500">{label}: </span>
      <span className="text-gray-200">{value}</span>
    </div>
  )
}

function formatConfidence(value: number | null | undefined) {
  if (value == null || Number.isNaN(value)) return '-'
  const normalized = Math.abs(value) <= 1 ? value * 100 : value
  return `${normalized.toFixed(normalized >= 10 ? 0 : 1)}%`
}
