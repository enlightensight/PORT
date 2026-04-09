import { useTrackingStore } from '../../store/useTrackingStore'

function KPIStat({ label, value, color }: { label: string; value: string | number; color: string }) {
  return (
    <div className="flex items-center gap-2 px-4 py-1">
      <div className={`w-2 h-2 rounded-full ${color}`} />
      <span className="text-xs text-gray-400">{label}</span>
      <span className="text-sm font-bold text-white">{value}</span>
    </div>
  )
}

export default function KPIBar() {
  const kpis = useTrackingStore((s) => s.kpis)
  const totalVehicles = useTrackingStore((s) => Object.keys(s.vehicles).length)
  const connected = useTrackingStore((s) => s.connected)

  return (
    <div className="h-9 bg-port-panel border-b border-port-border flex items-center justify-between px-2 shrink-0">
      <div className="flex items-center divide-x divide-port-border">
        <KPIStat label="Total" value={kpis?.total_vehicles ?? totalVehicles} color="bg-cyan-500" />
        <KPIStat label="Active" value={kpis?.active ?? '-'} color="bg-green-500" />
        <KPIStat label="Idle" value={kpis?.idle ?? '-'} color="bg-yellow-500" />
        <KPIStat label="Offline" value={kpis?.offline ?? '-'} color="bg-gray-500" />
        <KPIStat label="Alerts" value={kpis?.alerts ?? '-'} color="bg-red-500" />
        <KPIStat
          label="Avg Job"
          value={kpis?.avg_job_time_min != null ? `${kpis.avg_job_time_min}m` : '-'}
          color="bg-blue-500"
        />
      </div>
      <div className="flex items-center gap-2 pr-2">
        <div className={`w-2 h-2 rounded-full ${connected ? 'bg-green-500 animate-pulse' : 'bg-red-500'}`} />
        <span className="text-xs text-gray-500">{connected ? 'LIVE' : 'DISCONNECTED'}</span>
      </div>
    </div>
  )
}
