import { useTrackingStore } from '../../store/useTrackingStore'

const severityStyles: Record<string, string> = {
  critical: 'bg-red-900/40 border-red-500 text-red-300',
  high: 'bg-orange-900/40 border-orange-500 text-orange-300',
  medium: 'bg-yellow-900/40 border-yellow-500 text-yellow-300',
  low: 'bg-blue-900/40 border-blue-500 text-blue-300',
}

const typeIcons: Record<string, string> = {
  deviation: '\u26A0',
  idle_with_job: '\u23F8',
  offline: '\u26A1',
}

export default function AlertFeed() {
  const alerts = useTrackingStore((s) => s.alerts)
  const selectVehicle = useTrackingStore((s) => s.selectVehicle)
  const acknowledgeAlert = useTrackingStore((s) => s.acknowledgeAlert)
  const unacked = alerts.filter((a) => !a.acknowledged)

  const handleAcknowledge = (e: React.MouseEvent, alertId: string) => {
    e.stopPropagation()
    acknowledgeAlert(alertId)
    fetch(`/api/alerts/${alertId}/acknowledge`, { method: 'POST' }).catch(() => {})
  }

  if (unacked.length === 0) {
    return (
      <div className="h-10 bg-port-panel border-t border-port-border flex items-center px-4 shrink-0">
        <span className="text-xs text-gray-500">No active alerts</span>
      </div>
    )
  }

  return (
    <div className="h-12 bg-port-panel border-t border-port-border flex items-center gap-2 px-3 overflow-x-auto shrink-0">
      <span className="text-[10px] text-gray-500 shrink-0 mr-1">{unacked.length} ALERT{unacked.length > 1 ? 'S' : ''}</span>
      {unacked.slice(0, 10).map((alert) => (
        <button
          key={alert.id}
          onClick={() => selectVehicle(alert.vehicle_id)}
          className={`flex items-center gap-2 px-3 py-1 rounded border text-xs whitespace-nowrap shrink-0 hover:brightness-125 transition ${
            severityStyles[alert.severity] || severityStyles.medium
          }`}
        >
          <span>{typeIcons[alert.alert_type] || '\u26A0'}</span>
          <span className="font-medium">{alert.message}</span>
          <span className="text-[10px] opacity-60">
            {new Date(alert.created_at).toLocaleTimeString()}
          </span>
          <span
            onClick={(e) => handleAcknowledge(e, alert.id)}
            className="ml-1 text-[10px] opacity-50 hover:opacity-100 hover:text-white"
            title="Acknowledge"
          >
            &times;
          </span>
        </button>
      ))}
    </div>
  )
}
