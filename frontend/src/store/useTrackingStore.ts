import { create } from 'zustand'
import type { Vehicle, Zone, Alert, KPIs } from '../types'

interface TrackingState {
  vehicles: Record<string, Vehicle>
  zones: Zone[]
  lanes: any[]
  grids: any[]
  alerts: Alert[]
  kpis: KPIs | null
  selectedVehicleId: string | null
  connected: boolean

  setVehicles: (vehicles: Vehicle[] | Record<string, Vehicle>) => void
  updateVehicle: (data: Partial<Vehicle> & { vehicle_id: string }) => void
  setZones: (zones: Zone[]) => void
  setLanes: (lanes: any[]) => void
  setGrids: (grids: any[]) => void
  addAlert: (alert: Alert) => void
  setAlerts: (alerts: Alert[]) => void
  acknowledgeAlert: (id: string) => void
  setKPIs: (kpis: Partial<KPIs>) => void
  selectVehicle: (id: string | null) => void
  setConnected: (connected: boolean) => void
}

export const useTrackingStore = create<TrackingState>((set) => ({
  vehicles: {},
  zones: [],
  lanes: [],
  grids: [],
  alerts: [],
  kpis: null,
  selectedVehicleId: null,
  connected: false,

  setVehicles: (vehicles) =>
    set({
      vehicles: Array.isArray(vehicles)
        ? Object.fromEntries(vehicles.map((v) => [v.vehicle_id, v]))
        : vehicles,
    }),

  updateVehicle: (data) =>
    set((state) => {
      const existing = state.vehicles[data.vehicle_id] || {}
      
      // Update trail if new coordinates are provided
      let newTrail = existing.trail || []
      if (data.longitude != null && data.latitude != null) {
        const last = newTrail[newTrail.length - 1]
        if (!last || last[0] !== data.longitude || last[1] !== data.latitude) {
          newTrail = [...newTrail, [data.longitude, data.latitude]].slice(-20)
        }
      }

      return {
        vehicles: {
          ...state.vehicles,
          [data.vehicle_id]: { ...existing, ...data, trail: newTrail } as Vehicle,
        },
      }
    }),

  setZones: (zones) => set({ zones }),
  setLanes: (lanes) => set({ lanes }),
  setGrids: (grids) => set({ grids }),

  addAlert: (alert) =>
    set((state) => ({
      alerts: [alert, ...state.alerts].slice(0, 100),
    })),

  setAlerts: (alerts) => set({ alerts }),

  acknowledgeAlert: (id) =>
    set((state) => ({
      alerts: state.alerts.map((a) =>
        a.id === id ? { ...a, acknowledged: true } : a
      ),
    })),

  setKPIs: (kpis) =>
    set((state) => ({
      kpis: state.kpis ? { ...state.kpis, ...kpis } : (kpis as KPIs),
    })),
  selectVehicle: (id) => set({ selectedVehicleId: id }),
  setConnected: (connected) => set({ connected }),
}))
