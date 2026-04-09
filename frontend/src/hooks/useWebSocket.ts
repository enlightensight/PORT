import { useEffect, useRef } from 'react'
import { useTrackingStore } from '../store/useTrackingStore'

const WS_URL = '/ws'

export function useWebSocket() {
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    let mounted = true

    function connect() {
      if (!mounted) return

      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      const url = `${protocol}//${window.location.host}${WS_URL}`

      const ws = new WebSocket(url)
      wsRef.current = ws

      ws.onopen = () => {
        useTrackingStore.getState().setConnected(true)
        console.log('[WebSocket] Connected to', url)
      }

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data)
          const store = useTrackingStore.getState()

          switch (msg.type) {
            case 'initial_state':
              if (Array.isArray(msg.data)) {
                store.setVehicles(msg.data)
              } else if (msg.data && typeof msg.data === 'object') {
                if (Array.isArray(msg.data.vehicles)) store.setVehicles(msg.data.vehicles)
                if (Array.isArray(msg.data.zones)) store.setZones(msg.data.zones)
                if (Array.isArray(msg.data.lanes)) store.setLanes(msg.data.lanes)
                if (Array.isArray(msg.data.grids)) store.setGrids(msg.data.grids)
                if (msg.data.kpis) store.setKPIs(msg.data.kpis)
              }
              break
            case 'vehicle_update':
              store.updateVehicle(msg.data)
              break
            case 'alert':
              store.addAlert(msg.data)
              break
            case 'initial_alerts':
              store.setAlerts(msg.data)
              break
            case 'kpis':
            case 'kpi_update':
              store.setKPIs(msg.data)
              break
          }
        } catch (e) {
          console.error('WS parse error:', e)
        }
      }

      ws.onclose = () => {
        console.warn('[WebSocket] Disconnected from', url, 'reconnecting in 2s...')
        useTrackingStore.getState().setConnected(false)
        if (mounted) {
          reconnectTimer.current = setTimeout(connect, 2000)
        }
      }

      ws.onerror = (e) => {
        console.error('[WebSocket] Error:', e)
        ws.close()
      }
    }

    connect()

    // Ping keepalive
    const pingInterval = setInterval(() => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: 'ping' }))
      }
    }, 30000)

    return () => {
      mounted = false
      clearInterval(pingInterval)
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current)
      wsRef.current?.close()
    }
  }, [])
}
