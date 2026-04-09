import { useEffect } from 'react'
import { useWebSocket } from '../hooks/useWebSocket'
import { useTrackingStore } from '../store/useTrackingStore'
import KPIBar from '../components/layout/KPIBar'
import GateOpsBar from '../components/layout/GateOpsBar'
import AlertFeed from '../components/layout/AlertFeed'
import LiveMap from '../components/map/LiveMap'
import VehicleListPanel from '../components/panels/VehicleListPanel'
import VehicleDetailPanel from '../components/panels/VehicleDetailPanel'

export default function DashboardPage() {
  useWebSocket()

  // Fetch initial data via REST as fallback (vehicles show up even before simulator sends data)
  useEffect(() => {
    fetch('/api/vehicles')
      .then((r) => r.json())
      .then((data) => {
        const store = useTrackingStore.getState()
        // Only set if store is still empty (WS hasn't populated yet)
        if (Object.keys(store.vehicles).length === 0) {
          store.setVehicles(data)
        }
      })
      .catch(() => {})

    fetch('/api/alerts?acknowledged=false')
      .then((r) => r.json())
      .then((data) => {
        const store = useTrackingStore.getState()
        if (store.alerts.length === 0) {
          store.setAlerts(data)
        }
      })
      .catch(() => {})
  }, [])

  return (
    <div className="h-full flex flex-col">
      <KPIBar />
      <GateOpsBar />
      <div className="flex-1 flex overflow-hidden relative">
        <div className="flex-1 relative">
          <LiveMap />
          <VehicleDetailPanel />
        </div>
        <VehicleListPanel />
      </div>
      <AlertFeed />
    </div>
  )
}
