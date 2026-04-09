export interface Vehicle {
  vehicle_id: string
  vehicle_type: 'ITV' | 'RTG'
  driver_name?: string | null
  status: 'moving' | 'idle' | 'offline' | 'alert'
  latitude: number | null
  longitude: number | null
  raw_latitude?: number | null
  raw_longitude?: number | null
  is_display_snapped?: boolean
  heading: number | null
  speed: number
  zone_id: string | null
  last_update: string | null
  lane_id?: string | null
  grid_cell_id?: string | null
  lane_distance_m?: number | null
  map_confidence?: number | null
  active_job?: Job | null
  trail?: number[][]
}

export interface Zone {
  zone_id: string
  zone_name: string
  zone_type: string
  color: string
  coordinates: [number, number][]
}

export interface Job {
  job_id: string
  vehicle_id: string
  container_id: string | null
  pickup_zone: string
  drop_zone: string
  status: string
  assigned_at: string
  priority: number
}

export interface Alert {
  id: string
  vehicle_id: string
  alert_type: string
  severity: string
  message: string
  acknowledged: boolean
  created_at: string
}

export interface KPIs {
  total_vehicles?: number
  active?: number
  idle?: number
  offline?: number
  alerts?: number
  avg_job_time_min?: number
  gate_queue_count?: number
  gate_queue_length?: number
  gate_throughput_per_hour?: number
  gate_throughput_vehicles_per_hour?: number
  slot_adherence_pct?: number
  gate_slot_adherence_pct?: number
  avg_gate_wait_min?: number
  gate_avg_wait_min?: number
}

export interface TelemetryPoint {
  time: string
  latitude: number
  longitude: number
  heading: number | null
  speed: number
  zone_id: string | null
  lane_id?: string | null
  grid_cell_id?: string | null
  lane_distance_m?: number | null
  map_confidence?: number | null
}

export interface TosConnector {
  connector_id: string
  connector_name: string
  connector_type: string
  enabled: boolean
  status?: string | null
  source_system?: string | null
  source_path?: string | null
  source_url?: string | null
  sync_mode?: string | null
  poll_interval_minutes?: number | null
  last_sync_at?: string | null
  last_sync_status?: string | null
  last_sync_message?: string | null
  config?: Record<string, unknown> | null
}

export interface GatePass {
  gate_pass_id: string
  vehicle_id: string
  container_id?: string | null
  gate_slot_id?: string | null
  status: string
  issued_at?: string | null
  scheduled_at?: string | null
  checked_in_at?: string | null
  checked_out_at?: string | null
  queue_position?: number | null
  lane_id?: string | null
  notes?: string | null
}

export interface ReplayData {
  vehicle_id: string
  points: TelemetryPoint[]
  jobs: Job[]
  zone_events: { time: string; zone_id: string; event_type: string }[]
}
