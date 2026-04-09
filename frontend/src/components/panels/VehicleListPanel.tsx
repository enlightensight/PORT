import { useTrackingStore } from '../../store/useTrackingStore'
import type { Vehicle } from '../../types'

const statusColors: Record<string, string> = {
  moving: 'bg-green-500',
  idle: 'bg-yellow-500',
  offline: 'bg-gray-500',
  alert: 'bg-red-500',
}

const typeLabels: Record<string, string> = {
  ITV: 'ITV',
  RTG: 'RTG',
}

function VehicleRow({ vehicle }: { vehicle: Vehicle }) {
  const selectedId = useTrackingStore((s) => s.selectedVehicleId)
  const selectVehicle = useTrackingStore((s) => s.selectVehicle)
  const isSelected = selectedId === vehicle.vehicle_id

  const handleClick = () => {
    if (isSelected) {
      selectVehicle(null)
    } else {
      selectVehicle(vehicle.vehicle_id)
      // The LiveMap will handle the centering/zooming via its useEffect, 
      // but we can trigger a more aggressive zoom here if we want to.
      // Actually, LiveMap.tsx syncVehicleLayer already handles easeTo.
    }
  }

  return (
    <button
      onClick={handleClick}
      className={`w-full flex items-center gap-2 px-3 py-2 text-left hover:bg-white/5 transition ${
        isSelected ? 'bg-port-accent/10 border-l-2 border-port-accent' : 'border-l-2 border-transparent'
      }`}
    >
      <div className={`w-2 h-2 rounded-full shrink-0 ${statusColors[vehicle.status] || 'bg-gray-500'}`} />
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-1.5">
          <span className="text-xs font-bold text-white">{vehicle.vehicle_id}</span>
          <span className="text-[10px] px-1 py-0.5 rounded bg-gray-700 text-gray-300">
            {typeLabels[vehicle.vehicle_type] || vehicle.vehicle_type}
          </span>
        </div>
        <div className="text-[10px] text-gray-500 truncate">
          {vehicle.zone_id || 'Unknown zone'} &middot; {vehicle.speed.toFixed(0)} km/h
        </div>
      </div>
    </button>
  )
}

export default function VehicleListPanel() {
  const vehicles = useTrackingStore((s) => s.vehicles)
  const sorted = Object.values(vehicles).sort((a, b) => a.vehicle_id.localeCompare(b.vehicle_id))

  return (
    <div className="w-56 bg-port-panel border-l border-port-border flex flex-col shrink-0">
      <div className="px-3 py-2 border-b border-port-border">
        <span className="text-xs font-semibold text-gray-400 uppercase tracking-wider">Fleet</span>
        <span className="text-xs text-gray-600 ml-2">{sorted.length} vehicles</span>
      </div>
      <div className="flex-1 overflow-y-auto">
        {sorted.map((v) => (
          <VehicleRow key={v.vehicle_id} vehicle={v} />
        ))}
      </div>
    </div>
  )
}
