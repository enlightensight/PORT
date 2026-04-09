import { useState, useEffect, useCallback, type InputHTMLAttributes } from 'react'
import type { GatePass, TosConnector } from '../types'

type Tab = 'vehicles' | 'zones' | 'jobs' | 'system' | 'connector' | 'gate-pass'

interface VehicleRow {
  vehicle_id: string
  vehicle_type: string
  driver_name: string | null
  status: string
}

interface ZoneRow {
  zone_id: string
  zone_name: string
  zone_type: string
  color: string
}

interface JobRow {
  job_id: string
  vehicle_id: string
  container_id: string | null
  pickup_zone: string
  drop_zone: string
  status: string
  assigned_at: string
  priority: number
}

interface SystemStats {
  vehicles: number
  telemetry_records: number
  zones: number
  jobs: number
  websocket_connections: number
}

type ConnectorFormState = {
  connector_name: string
  connector_type: string
  enabled: boolean
  source_system: string
  source_path: string
  source_url: string
  sync_mode: string
  poll_interval_minutes: string
  config_json: string
}

type GatePassFormState = {
  vehicle_id: string
  container_id: string
  gate_slot_id: string
  scheduled_at: string
  status: string
  lane_id: string
  notes: string
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)
  const text = await res.text()
  const body = text ? safeParseJson(text) : null

  if (!res.ok) {
    throw new Error(extractErrorMessage(body, res.statusText || `Request failed (${res.status})`))
  }

  return body as T
}

function safeParseJson(text: string) {
  try {
    return JSON.parse(text) as unknown
  } catch {
    return text
  }
}

function extractErrorMessage(payload: unknown, fallback: string) {
  if (typeof payload === 'string' && payload.trim()) {
    return payload
  }

  if (payload && typeof payload === 'object') {
    const data = payload as Record<string, unknown>
    if (typeof data.detail === 'string') return data.detail
    if (typeof data.message === 'string') return data.message
    if (Array.isArray(data.detail)) {
      const first = data.detail[0] as Record<string, unknown> | undefined
      if (first && typeof first.msg === 'string') return first.msg
    }
  }

  return fallback
}

function prettyJson(value: unknown) {
  return JSON.stringify(value ?? {}, null, 2)
}

function unwrapArray<T>(payload: unknown, keys: string[]) {
  if (Array.isArray(payload)) return payload as T[]
  if (payload && typeof payload === 'object') {
    const data = payload as Record<string, unknown>
    for (const key of keys) {
      const candidate = data[key]
      if (Array.isArray(candidate)) return candidate as T[]
    }
  }
  return []
}

function normalizeConnectorConfig(form: ConnectorFormState) {
  const config = form.config_json.trim()
  let parsed: Record<string, unknown> | null = null

  if (config) {
    const payload = safeParseJson(config)
    if (typeof payload !== 'object' || payload === null || Array.isArray(payload)) {
      throw new Error('Connector config must be valid JSON.')
    }
    parsed = payload as Record<string, unknown>
  }

  const body: Record<string, unknown> = {
    connector_name: form.connector_name.trim(),
    connector_type: form.connector_type.trim(),
    enabled: form.enabled,
    source_system: form.source_system.trim() || null,
    source_path: form.source_path.trim() || null,
    source_url: form.source_url.trim() || null,
    sync_mode: form.sync_mode.trim() || null,
    poll_interval_minutes: form.poll_interval_minutes.trim() ? Number(form.poll_interval_minutes) : null,
    config: parsed ?? {},
  }

  if (!body.connector_name || !body.connector_type) {
    throw new Error('Connector name and connector type are required.')
  }

  if (body.poll_interval_minutes != null && Number.isNaN(body.poll_interval_minutes)) {
    throw new Error('Poll interval must be a number.')
  }

  return body
}

function normalizeGatePassPayload(form: GatePassFormState) {
  const vehicle_id = form.vehicle_id.trim()
  if (!vehicle_id) throw new Error('Vehicle ID is required.')
  const scheduledAt = form.scheduled_at ? new Date(form.scheduled_at).toISOString() : null

  const body: Record<string, unknown> = {
    vehicle_id,
    container_id: form.container_id.trim() || null,
    gate_slot_id: form.gate_slot_id.trim() || null,
    scheduled_at: scheduledAt,
    status: form.status || 'issued',
    lane_id: form.lane_id.trim() || null,
    notes: form.notes.trim() || null,
  }

  return body
}

export default function AdminPage() {
  const [tab, setTab] = useState<Tab>('vehicles')

  const tabs: { key: Tab; label: string }[] = [
    { key: 'vehicles', label: 'Vehicles' },
    { key: 'zones', label: 'Zones' },
    { key: 'jobs', label: 'Jobs' },
    { key: 'system', label: 'System' },
    { key: 'connector', label: 'TOS Connector' },
    { key: 'gate-pass', label: 'Gate Pass' },
  ]

  return (
    <div className="h-full flex flex-col bg-port-bg text-gray-200">
      <div className="flex border-b border-port-border bg-port-panel">
        {tabs.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-5 py-2.5 text-xs font-medium transition ${
              tab === t.key
                ? 'border-b-2 border-port-accent text-port-accent'
                : 'text-gray-400 hover:text-white'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div className="flex-1 overflow-auto p-4">
        {tab === 'vehicles' && <VehiclesTab />}
        {tab === 'zones' && <ZonesTab />}
        {tab === 'jobs' && <JobsTab />}
        {tab === 'system' && <SystemTab />}
        {tab === 'connector' && <ConnectorTab />}
        {tab === 'gate-pass' && <GatePassTab />}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Vehicles Tab                                                        */
/* ------------------------------------------------------------------ */

function VehiclesTab() {
  const [vehicles, setVehicles] = useState<VehicleRow[]>([])
  const [showAdd, setShowAdd] = useState(false)
  const [editId, setEditId] = useState<string | null>(null)
  const [form, setForm] = useState({ vehicle_id: '', vehicle_type: 'ITV', driver_name: '' })
  const [editForm, setEditForm] = useState({ vehicle_type: '', driver_name: '' })

  const load = useCallback(() => {
    fetch('/api/vehicles')
      .then((r) => r.json())
      .then((data) => setVehicles(data))
      .catch(console.error)
  }, [])

  useEffect(() => { load() }, [load])

  const handleAdd = async () => {
    const res = await fetch('/api/admin/vehicles', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        vehicle_id: form.vehicle_id,
        vehicle_type: form.vehicle_type,
        driver_name: form.driver_name || null,
      }),
    })
    if (res.ok) {
      setShowAdd(false)
      setForm({ vehicle_id: '', vehicle_type: 'ITV', driver_name: '' })
      load()
    } else {
      const err = await res.json()
      alert(err.detail || 'Failed to create vehicle')
    }
  }

  const handleEdit = async (vid: string) => {
    const body: Record<string, string> = {}
    if (editForm.vehicle_type) body.vehicle_type = editForm.vehicle_type
    if (editForm.driver_name !== undefined) body.driver_name = editForm.driver_name

    const res = await fetch(`/api/admin/vehicles/${vid}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (res.ok) {
      setEditId(null)
      load()
    }
  }

  const handleDelete = async (vid: string) => {
    if (!confirm(`Delete vehicle ${vid} and all its telemetry data?`)) return
    const res = await fetch(`/api/admin/vehicles/${vid}`, { method: 'DELETE' })
    if (res.ok) load()
  }

  return (
    <div>
      <div className="flex justify-between items-center mb-3">
        <h2 className="text-sm font-semibold text-white">Vehicles</h2>
        <button
          onClick={() => setShowAdd(!showAdd)}
          className="px-3 py-1.5 text-xs bg-port-accent text-white rounded hover:bg-port-accent/80"
        >
          {showAdd ? 'Cancel' : '+ Add Vehicle'}
        </button>
      </div>

      <table className="w-full text-xs">
        <thead>
          <tr className="text-gray-400 border-b border-port-border">
            <th className="text-left py-2 px-3">Vehicle ID</th>
            <th className="text-left py-2 px-3">Type</th>
            <th className="text-left py-2 px-3">Driver</th>
            <th className="text-left py-2 px-3">Status</th>
            <th className="text-right py-2 px-3">Actions</th>
          </tr>
        </thead>
        <tbody>
          {showAdd && (
            <tr className="border-b border-port-border bg-port-panel/50">
              <td className="py-2 px-3">
                <input
                  value={form.vehicle_id}
                  onChange={(e) => setForm({ ...form, vehicle_id: e.target.value })}
                  placeholder="ITV-XXX"
                  className="bg-port-bg border border-port-border rounded px-2 py-1 w-28 text-xs text-white"
                />
              </td>
              <td className="py-2 px-3">
                <select
                  value={form.vehicle_type}
                  onChange={(e) => setForm({ ...form, vehicle_type: e.target.value })}
                  className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs text-white"
                >
                  <option value="ITV">ITV</option>
                  <option value="RTG">RTG</option>
                </select>
              </td>
              <td className="py-2 px-3">
                <input
                  value={form.driver_name}
                  onChange={(e) => setForm({ ...form, driver_name: e.target.value })}
                  placeholder="Driver name"
                  className="bg-port-bg border border-port-border rounded px-2 py-1 w-32 text-xs text-white"
                />
              </td>
              <td className="py-2 px-3 text-gray-500">-</td>
              <td className="py-2 px-3 text-right">
                <button onClick={handleAdd} className="text-green-400 hover:text-green-300 mr-2">Save</button>
              </td>
            </tr>
          )}
          {vehicles.map((v) => (
            <tr key={v.vehicle_id} className="border-b border-port-border/50 hover:bg-port-panel/30">
              <td className="py-2 px-3 font-mono">{v.vehicle_id}</td>
              <td className="py-2 px-3">
                {editId === v.vehicle_id ? (
                  <select
                    value={editForm.vehicle_type}
                    onChange={(e) => setEditForm({ ...editForm, vehicle_type: e.target.value })}
                    className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs text-white"
                  >
                    <option value="ITV">ITV</option>
                    <option value="RTG">RTG</option>
                  </select>
                ) : (
                  <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                    v.vehicle_type === 'RTG' ? 'bg-purple-900/50 text-purple-300' : 'bg-blue-900/50 text-blue-300'
                  }`}>
                    {v.vehicle_type}
                  </span>
                )}
              </td>
              <td className="py-2 px-3">
                {editId === v.vehicle_id ? (
                  <input
                    value={editForm.driver_name}
                    onChange={(e) => setEditForm({ ...editForm, driver_name: e.target.value })}
                    className="bg-port-bg border border-port-border rounded px-2 py-1 w-32 text-xs text-white"
                  />
                ) : (
                  v.driver_name || <span className="text-gray-500">-</span>
                )}
              </td>
              <td className="py-2 px-3">
                <StatusBadge status={v.status} />
              </td>
              <td className="py-2 px-3 text-right">
                {editId === v.vehicle_id ? (
                  <>
                    <button onClick={() => handleEdit(v.vehicle_id)} className="text-green-400 hover:text-green-300 mr-2">Save</button>
                    <button onClick={() => setEditId(null)} className="text-gray-400 hover:text-white">Cancel</button>
                  </>
                ) : (
                  <>
                    <button
                      onClick={() => {
                        setEditId(v.vehicle_id)
                        setEditForm({ vehicle_type: v.vehicle_type, driver_name: v.driver_name || '' })
                      }}
                      className="text-blue-400 hover:text-blue-300 mr-2"
                    >
                      Edit
                    </button>
                    <button onClick={() => handleDelete(v.vehicle_id)} className="text-red-400 hover:text-red-300">
                      Delete
                    </button>
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {vehicles.length === 0 && !showAdd && (
        <p className="text-center text-gray-500 py-8 text-xs">No vehicles registered</p>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Zones Tab                                                           */
/* ------------------------------------------------------------------ */

function ZonesTab() {
  const [zones, setZones] = useState<ZoneRow[]>([])

  useEffect(() => {
    fetch('/api/zones')
      .then((r) => r.json())
      .then(setZones)
      .catch(console.error)
  }, [])

  return (
    <div>
      <h2 className="text-sm font-semibold text-white mb-3">Zones</h2>
      <table className="w-full text-xs">
        <thead>
          <tr className="text-gray-400 border-b border-port-border">
            <th className="text-left py-2 px-3">Zone ID</th>
            <th className="text-left py-2 px-3">Name</th>
            <th className="text-left py-2 px-3">Type</th>
            <th className="text-left py-2 px-3">Color</th>
          </tr>
        </thead>
        <tbody>
          {zones.map((z) => (
            <tr key={z.zone_id} className="border-b border-port-border/50 hover:bg-port-panel/30">
              <td className="py-2 px-3 font-mono">{z.zone_id}</td>
              <td className="py-2 px-3">{z.zone_name}</td>
              <td className="py-2 px-3">
                <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-gray-700 text-gray-300">{z.zone_type}</span>
              </td>
              <td className="py-2 px-3 flex items-center gap-2">
                <span className="inline-block w-4 h-4 rounded" style={{ backgroundColor: z.color }} />
                <span className="text-gray-400 font-mono">{z.color}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Jobs Tab                                                            */
/* ------------------------------------------------------------------ */

function JobsTab() {
  const [jobs, setJobs] = useState<JobRow[]>([])
  const [statusFilter, setStatusFilter] = useState('')
  const [importing, setImporting] = useState(false)

  const load = useCallback(() => {
    const params = statusFilter ? `?status=${statusFilter}` : ''
    fetch(`/api/jobs${params}`)
      .then((r) => r.json())
      .then(setJobs)
      .catch(console.error)
  }, [statusFilter])

  useEffect(() => { load() }, [load])

  const handleCsvImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setImporting(true)
    const formData = new FormData()
    formData.append('file', file)
    try {
      const res = await fetch('/api/jobs/import-csv', { method: 'POST', body: formData })
      const data = await res.json()
      alert(`Imported ${data.imported} jobs`)
      load()
    } catch {
      alert('CSV import failed')
    }
    setImporting(false)
    e.target.value = ''
  }

  return (
    <div>
      <div className="flex justify-between items-center mb-3">
        <h2 className="text-sm font-semibold text-white">Jobs</h2>
        <div className="flex items-center gap-3">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="bg-port-bg border border-port-border rounded px-2 py-1 text-xs text-white"
          >
            <option value="">All Status</option>
            <option value="assigned">Assigned</option>
            <option value="in_progress">In Progress</option>
            <option value="completed">Completed</option>
          </select>
          <label className="px-3 py-1.5 text-xs bg-port-accent text-white rounded hover:bg-port-accent/80 cursor-pointer">
            {importing ? 'Importing...' : 'Import CSV'}
            <input type="file" accept=".csv" onChange={handleCsvImport} className="hidden" />
          </label>
        </div>
      </div>

      <table className="w-full text-xs">
        <thead>
          <tr className="text-gray-400 border-b border-port-border">
            <th className="text-left py-2 px-3">Job ID</th>
            <th className="text-left py-2 px-3">Vehicle</th>
            <th className="text-left py-2 px-3">Container</th>
            <th className="text-left py-2 px-3">Pickup</th>
            <th className="text-left py-2 px-3">Drop</th>
            <th className="text-left py-2 px-3">Status</th>
            <th className="text-left py-2 px-3">Assigned</th>
          </tr>
        </thead>
        <tbody>
          {jobs.map((j) => (
            <tr key={j.job_id} className="border-b border-port-border/50 hover:bg-port-panel/30">
              <td className="py-2 px-3 font-mono">{j.job_id}</td>
              <td className="py-2 px-3 font-mono">{j.vehicle_id}</td>
              <td className="py-2 px-3 font-mono text-gray-400">{j.container_id || '-'}</td>
              <td className="py-2 px-3">{j.pickup_zone}</td>
              <td className="py-2 px-3">{j.drop_zone}</td>
              <td className="py-2 px-3"><StatusBadge status={j.status} /></td>
              <td className="py-2 px-3 text-gray-400">{new Date(j.assigned_at).toLocaleString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {jobs.length === 0 && (
        <p className="text-center text-gray-500 py-8 text-xs">No jobs found</p>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* System Tab                                                          */
/* ------------------------------------------------------------------ */

function SystemTab() {
  const [stats, setStats] = useState<SystemStats | null>(null)

  useEffect(() => {
    const load = () => {
      fetch('/api/admin/system-stats')
        .then((r) => r.json())
        .then(setStats)
        .catch(console.error)
    }
    load()
    const iv = setInterval(load, 10000)
    return () => clearInterval(iv)
  }, [])

  if (!stats) return <p className="text-gray-500 text-xs">Loading...</p>

  const cards: { label: string; value: number | string; color: string }[] = [
    { label: 'Vehicles', value: stats.vehicles, color: 'bg-blue-500/20 text-blue-400' },
    { label: 'Telemetry Records', value: stats.telemetry_records.toLocaleString(), color: 'bg-green-500/20 text-green-400' },
    { label: 'Active Zones', value: stats.zones, color: 'bg-purple-500/20 text-purple-400' },
    { label: 'Total Jobs', value: stats.jobs, color: 'bg-amber-500/20 text-amber-400' },
    { label: 'WebSocket Clients', value: stats.websocket_connections, color: 'bg-cyan-500/20 text-cyan-400' },
  ]

  return (
    <div>
      <h2 className="text-sm font-semibold text-white mb-3">System Health</h2>
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
        {cards.map((c) => (
          <div key={c.label} className={`rounded-lg p-4 ${c.color} border border-port-border`}>
            <div className="text-2xl font-bold">{c.value}</div>
            <div className="text-[11px] mt-1 opacity-80">{c.label}</div>
          </div>
        ))}
      </div>
      <p className="text-[10px] text-gray-500 mt-3">Auto-refreshes every 10 seconds</p>
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* TOS Connector Tab                                                   */
/* ------------------------------------------------------------------ */

function ConnectorTab() {
  const [connectors, setConnectors] = useState<TosConnector[]>([])
  const [selectedConnectorId, setSelectedConnectorId] = useState<string | null>(null)
  const [form, setForm] = useState<ConnectorFormState>({
    connector_name: '',
    connector_type: 'csv',
    enabled: true,
    source_system: '',
    source_path: '',
    source_url: '',
    sync_mode: 'manual',
    poll_interval_minutes: '',
    config_json: prettyJson({}),
  })
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const selectedConnector = connectors.find((connector) => connector.connector_id === selectedConnectorId) || null

  const syncFormFromConnector = useCallback((connector: TosConnector | null) => {
    setForm({
      connector_name: connector?.connector_name ?? '',
      connector_type: connector?.connector_type ?? 'csv',
      enabled: connector?.enabled ?? true,
      source_system: connector?.source_system ?? '',
      source_path: connector?.source_path ?? '',
      source_url: connector?.source_url ?? '',
      sync_mode: connector?.sync_mode ?? 'manual',
      poll_interval_minutes:
        connector?.poll_interval_minutes != null ? String(connector.poll_interval_minutes) : '',
      config_json: prettyJson(connector?.config ?? {}),
    })
  }, [])

  const loadConnectors = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = unwrapArray<TosConnector>(await requestJson<unknown>('/api/tos/connectors'), [
        'items',
        'data',
        'results',
        'connectors',
      ])
      setConnectors(data)
      setSelectedConnectorId((current) => current ?? data[0]?.connector_id ?? null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load connector config')
      setConnectors([])
      setSelectedConnectorId(null)
      syncFormFromConnector(null)
    } finally {
      setLoading(false)
    }
  }, [syncFormFromConnector])

  useEffect(() => {
    loadConnectors()
  }, [loadConnectors])

  useEffect(() => {
    if (connectors.length > 0 && !selectedConnector) {
      setSelectedConnectorId(connectors[0].connector_id)
    }
  }, [connectors, selectedConnector])

  useEffect(() => {
    syncFormFromConnector(selectedConnector)
  }, [selectedConnector, syncFormFromConnector])

  const handleSave = async () => {
    setSaving(true)
    setError(null)
    setNotice(null)
    try {
      const payload = normalizeConnectorConfig(form)
      const url = selectedConnector ? `/api/tos/connectors/${selectedConnector.connector_id}` : '/api/tos/connectors'
      const method = selectedConnector ? 'PUT' : 'POST'
      await requestJson<TosConnector>(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      setNotice(selectedConnector ? 'Connector updated.' : 'Connector created.')
      await loadConnectors()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save connector')
    } finally {
      setSaving(false)
    }
  }

  const handleSyncNow = async () => {
    if (!selectedConnector) return
    setSyncing(true)
    setError(null)
    setNotice(null)
    try {
      await requestJson(`/api/tos/connectors/${selectedConnector.connector_id}/sync`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ trigger: 'manual' }),
      })
      setNotice('Sync job triggered.')
      await loadConnectors()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to trigger sync')
    } finally {
      setSyncing(false)
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-white">TOS Connector</h2>
          <p className="text-[11px] text-gray-500 mt-1">
            Inspect the current connector config, update it, and kick off a sync without leaving the admin console.
          </p>
        </div>
        <button
          onClick={loadConnectors}
          className="px-3 py-1.5 text-xs bg-port-bg border border-port-border rounded hover:border-port-accent text-gray-200"
        >
          Refresh
        </button>
      </div>

      {error && <Banner tone="red" text={error} />}
      {notice && <Banner tone="green" text={notice} />}

      <div className="grid lg:grid-cols-[260px_minmax(0,1fr)] gap-4">
        <div className="rounded-lg border border-port-border bg-port-panel/60 overflow-hidden">
          <div className="px-3 py-2 border-b border-port-border flex items-center justify-between">
            <span className="text-xs font-semibold text-gray-300">Connectors</span>
            <span className="text-[10px] text-gray-500">{connectors.length}</span>
          </div>
          <div className="max-h-[28rem] overflow-y-auto">
            {loading && connectors.length === 0 ? (
              <div className="px-3 py-4 text-xs text-gray-500">Loading connector config...</div>
            ) : connectors.length === 0 ? (
              <div className="px-3 py-4 text-xs text-gray-500">
                No connector returned yet. You can still fill out the form and save a new one if the backend supports it.
              </div>
            ) : (
              connectors.map((connector) => {
                const active = connector.connector_id === selectedConnectorId
                return (
                  <button
                    key={connector.connector_id}
                    onClick={() => setSelectedConnectorId(connector.connector_id)}
                    className={`w-full text-left px-3 py-2 border-b border-port-border/60 transition ${
                      active ? 'bg-port-accent/10' : 'hover:bg-white/5'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-white truncate">{connector.connector_name}</div>
                        <div className="text-[10px] text-gray-500 font-mono truncate">{connector.connector_id}</div>
                      </div>
                      <StatusBadge status={connector.status || (connector.enabled ? 'enabled' : 'disabled')} />
                    </div>
                    <div className="mt-1 flex items-center gap-2 text-[10px] text-gray-500">
                      <span className="px-1.5 py-0.5 rounded bg-gray-700 text-gray-200">{connector.connector_type}</span>
                      <span>{connector.sync_mode || 'manual'}</span>
                    </div>
                  </button>
                )
              })
            )}
          </div>
        </div>

        <div className="space-y-4">
          <div className="rounded-lg border border-port-border bg-port-panel/60 p-4">
            <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
              <div>
                <div className="text-xs font-semibold text-white">Current config</div>
                <div className="text-[11px] text-gray-500">
                  {selectedConnector ? `Editing ${selectedConnector.connector_name}` : 'Create a connector or load one from the list.'}
                </div>
              </div>
              {selectedConnector && (
                <div className="flex items-center gap-2 text-[10px] text-gray-400">
                  <span className="px-1.5 py-0.5 rounded bg-gray-700 text-gray-200">
                    last sync: {selectedConnector.last_sync_at ? new Date(selectedConnector.last_sync_at).toLocaleString() : 'never'}
                  </span>
                  <span className="px-1.5 py-0.5 rounded bg-gray-700 text-gray-200">
                    status: {selectedConnector.last_sync_status || 'unknown'}
                  </span>
                </div>
              )}
            </div>

            {selectedConnector && (
              <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-3 mb-4 text-xs">
                <InfoTile label="Connector ID" value={selectedConnector.connector_id} mono />
                <InfoTile label="Type" value={selectedConnector.connector_type} />
                <InfoTile label="Enabled" value={selectedConnector.enabled ? 'Yes' : 'No'} />
                <InfoTile label="Source" value={selectedConnector.source_path || selectedConnector.source_url || selectedConnector.source_system || '-'} />
              </div>
            )}

            <div className="grid md:grid-cols-2 gap-3">
              <Field
                label="Connector name"
                value={form.connector_name}
                onChange={(value) => setForm((current) => ({ ...current, connector_name: value }))}
                placeholder="Inbound CSV connector"
              />
              <SelectField
                label="Connector type"
                value={form.connector_type}
                onChange={(value) => setForm((current) => ({ ...current, connector_type: value }))}
                options={['csv', 'api', 'db_view']}
              />
              <SelectField
                label="Sync mode"
                value={form.sync_mode}
                onChange={(value) => setForm((current) => ({ ...current, sync_mode: value }))}
                options={['manual', 'scheduled', 'realtime']}
              />
              <Field
                label="Poll interval (min)"
                value={form.poll_interval_minutes}
                onChange={(value) => setForm((current) => ({ ...current, poll_interval_minutes: value }))}
                placeholder="15"
                inputMode="numeric"
              />
              <Field
                label="Source system"
                value={form.source_system}
                onChange={(value) => setForm((current) => ({ ...current, source_system: value }))}
                placeholder="TOS / ERP system name"
              />
              <Field
                label="Source path"
                value={form.source_path}
                onChange={(value) => setForm((current) => ({ ...current, source_path: value }))}
                placeholder="/data/inbound/jobs.csv"
              />
              <Field
                label="Source URL"
                value={form.source_url}
                onChange={(value) => setForm((current) => ({ ...current, source_url: value }))}
                placeholder="https://tos.example/api/jobs"
              />
              <label className="flex items-center gap-2 self-end text-xs text-gray-300 px-2 py-2">
                <input
                  type="checkbox"
                  checked={form.enabled}
                  onChange={(e) => setForm((current) => ({ ...current, enabled: e.target.checked }))}
                  className="accent-port-accent"
                />
                Enabled
              </label>
            </div>

            <div className="mt-3">
              <label className="block text-xs text-gray-400 mb-1">Advanced config JSON</label>
              <textarea
                value={form.config_json}
                onChange={(e) => setForm((current) => ({ ...current, config_json: e.target.value }))}
                rows={8}
                className="w-full bg-port-bg border border-port-border rounded px-3 py-2 text-xs text-white font-mono focus:outline-none focus:border-port-accent"
                placeholder='{"api_key": "...", "warehouse": "north"}'
              />
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              <button
                onClick={handleSave}
                disabled={saving}
                className="px-3 py-1.5 text-xs bg-port-accent text-white rounded hover:bg-port-accent/80 disabled:opacity-60"
              >
                {saving ? 'Saving...' : selectedConnector ? 'Update config' : 'Create connector'}
              </button>
              <button
                onClick={handleSyncNow}
                disabled={syncing || !selectedConnector}
                className="px-3 py-1.5 text-xs bg-port-bg border border-port-border rounded hover:border-port-accent text-gray-200 disabled:opacity-60"
              >
                {syncing ? 'Triggering...' : 'Sync now'}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Gate Pass Tab                                                       */
/* ------------------------------------------------------------------ */

function GatePassTab() {
  const [passes, setPasses] = useState<GatePass[]>([])
  const [loading, setLoading] = useState(false)
  const [creating, setCreating] = useState(false)
  const [updatingId, setUpdatingId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [form, setForm] = useState<GatePassFormState>({
    vehicle_id: '',
    container_id: '',
    gate_slot_id: '',
    scheduled_at: '',
    status: 'issued',
    lane_id: '',
    notes: '',
  })

  const loadPasses = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = unwrapArray<GatePass>(await requestJson<unknown>('/api/gate/passes'), [
        'items',
        'data',
        'results',
        'passes',
      ])
      setPasses(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load gate passes')
      setPasses([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadPasses()
  }, [loadPasses])

  const handleCreate = async () => {
    setCreating(true)
    setError(null)
    setNotice(null)
    try {
      const payload = normalizeGatePassPayload(form)
      await requestJson<GatePass>('/api/gate/passes', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      setNotice('Gate pass created.')
      setForm({
        vehicle_id: '',
        container_id: '',
        gate_slot_id: '',
        scheduled_at: '',
        status: 'issued',
        lane_id: '',
        notes: '',
      })
      await loadPasses()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create gate pass')
    } finally {
      setCreating(false)
    }
  }

  const updateStatus = async (passId: string, status: string) => {
    setUpdatingId(passId)
    setError(null)
    setNotice(null)
    try {
      await requestJson(`/api/gate/passes/${passId}/status`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status }),
      })
      setNotice(`Gate pass ${passId} marked ${status}.`)
      await loadPasses()
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to update ${passId}`)
    } finally {
      setUpdatingId(null)
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-white">Gate Pass</h2>
          <p className="text-[11px] text-gray-500 mt-1">
            Issue passes, update lifecycle status, and keep the gate queue visible for operators.
          </p>
        </div>
        <button
          onClick={loadPasses}
          className="px-3 py-1.5 text-xs bg-port-bg border border-port-border rounded hover:border-port-accent text-gray-200"
        >
          Refresh
        </button>
      </div>

      {error && <Banner tone="red" text={error} />}
      {notice && <Banner tone="green" text={notice} />}

      <div className="grid lg:grid-cols-[minmax(0,1fr)_360px] gap-4 items-start">
        <div className="rounded-lg border border-port-border bg-port-panel/60 overflow-hidden">
          <div className="px-3 py-2 border-b border-port-border flex items-center justify-between">
            <span className="text-xs font-semibold text-gray-300">Gate passes</span>
            <span className="text-[10px] text-gray-500">{passes.length}</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-gray-400 border-b border-port-border">
                  <th className="text-left py-2 px-3">Pass</th>
                  <th className="text-left py-2 px-3">Vehicle</th>
                  <th className="text-left py-2 px-3">Slot</th>
                  <th className="text-left py-2 px-3">Queue</th>
                  <th className="text-left py-2 px-3">Status</th>
                  <th className="text-right py-2 px-3">Actions</th>
                </tr>
              </thead>
              <tbody>
                {loading && passes.length === 0 ? (
                  <tr>
                    <td className="px-3 py-4 text-gray-500" colSpan={6}>
                      Loading passes...
                    </td>
                  </tr>
                ) : passes.length === 0 ? (
                  <tr>
                    <td className="px-3 py-4 text-gray-500" colSpan={6}>
                      No gate passes yet.
                    </td>
                  </tr>
                ) : (
                  passes.map((pass) => (
                    <tr key={pass.gate_pass_id} className="border-b border-port-border/50 hover:bg-port-panel/30">
                      <td className="py-2 px-3 font-mono">{pass.gate_pass_id}</td>
                      <td className="py-2 px-3 font-mono">{pass.vehicle_id}</td>
                      <td className="py-2 px-3 font-mono text-gray-400">{pass.gate_slot_id || '-'}</td>
                      <td className="py-2 px-3">{pass.queue_position != null ? `#${pass.queue_position}` : '-'}</td>
                      <td className="py-2 px-3">
                        <StatusBadge status={pass.status} />
                      </td>
                      <td className="py-2 px-3 text-right">
                        <div className="inline-flex flex-wrap justify-end gap-2">
                          {pass.status !== 'checked_in' && (
                            <button
                              onClick={() => updateStatus(pass.gate_pass_id, 'checked_in')}
                              disabled={updatingId === pass.gate_pass_id}
                              className="text-blue-400 hover:text-blue-300 disabled:opacity-50"
                            >
                              Check in
                            </button>
                          )}
                          {pass.status !== 'loaded' && (
                            <button
                              onClick={() => updateStatus(pass.gate_pass_id, 'loaded')}
                              disabled={updatingId === pass.gate_pass_id}
                              className="text-amber-400 hover:text-amber-300 disabled:opacity-50"
                            >
                              Load
                            </button>
                          )}
                          {pass.status !== 'checked_out' && (
                            <button
                              onClick={() => updateStatus(pass.gate_pass_id, 'checked_out')}
                              disabled={updatingId === pass.gate_pass_id}
                              className="text-green-400 hover:text-green-300 disabled:opacity-50"
                            >
                              Check out
                            </button>
                          )}
                          {pass.status !== 'cancelled' && (
                            <button
                              onClick={() => updateStatus(pass.gate_pass_id, 'cancelled')}
                              disabled={updatingId === pass.gate_pass_id}
                              className="text-red-400 hover:text-red-300 disabled:opacity-50"
                            >
                              Cancel
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-lg border border-port-border bg-port-panel/60 p-4 space-y-3">
          <div>
            <div className="text-xs font-semibold text-white">Create pass</div>
            <div className="text-[11px] text-gray-500 mt-1">
              Issue a new pass for a vehicle and optionally anchor it to a slot or lane.
            </div>
          </div>

          <Field
            label="Vehicle ID"
            value={form.vehicle_id}
            onChange={(value) => setForm((current) => ({ ...current, vehicle_id: value }))}
            placeholder="ITV-001"
          />
          <Field
            label="Container ID"
            value={form.container_id}
            onChange={(value) => setForm((current) => ({ ...current, container_id: value }))}
            placeholder="CONT-1234"
          />
          <div className="grid grid-cols-2 gap-3">
            <Field
              label="Gate slot"
              value={form.gate_slot_id}
              onChange={(value) => setForm((current) => ({ ...current, gate_slot_id: value }))}
              placeholder="slot-14"
            />
            <Field
              label="Lane ID"
              value={form.lane_id}
              onChange={(value) => setForm((current) => ({ ...current, lane_id: value }))}
              placeholder="lane-east-2"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field
              label="Scheduled at"
              value={form.scheduled_at}
              onChange={(value) => setForm((current) => ({ ...current, scheduled_at: value }))}
              inputType="datetime-local"
            />
            <SelectField
              label="Initial status"
              value={form.status}
              onChange={(value) => setForm((current) => ({ ...current, status: value }))}
              options={['issued', 'checked_in', 'loaded', 'checked_out', 'cancelled']}
            />
          </div>
          <div>
            <label className="block text-xs text-gray-400 mb-1">Notes</label>
            <textarea
              value={form.notes}
              onChange={(e) => setForm((current) => ({ ...current, notes: e.target.value }))}
              rows={4}
              className="w-full bg-port-bg border border-port-border rounded px-3 py-2 text-xs text-white focus:outline-none focus:border-port-accent"
              placeholder="Gate booking notes, exceptions, driver instructions..."
            />
          </div>

          <button
            onClick={handleCreate}
            disabled={creating}
            className="w-full px-3 py-2 text-xs bg-port-accent text-white rounded hover:bg-port-accent/80 disabled:opacity-60"
          >
            {creating ? 'Creating...' : 'Create pass'}
          </button>
        </div>
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Shared components                                                   */
/* ------------------------------------------------------------------ */

function Banner({ tone, text }: { tone: 'red' | 'green'; text: string }) {
  const classes =
    tone === 'red'
      ? 'border-red-900/60 bg-red-950/40 text-red-300'
      : 'border-green-900/60 bg-green-950/30 text-green-300'

  return <div className={`rounded border px-3 py-2 text-xs ${classes}`}>{text}</div>
}

function InfoTile({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="rounded border border-port-border bg-port-bg/60 px-3 py-2">
      <div className="text-[10px] uppercase tracking-[0.18em] text-gray-500">{label}</div>
      <div className={`mt-1 text-xs text-white ${mono ? 'font-mono' : ''} truncate`}>{value}</div>
    </div>
  )
}

function Field({
  label,
  value,
  onChange,
  placeholder,
  inputType = 'text',
  inputMode,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  placeholder?: string
  inputType?: 'text' | 'datetime-local' | 'number'
  inputMode?: InputHTMLAttributes<HTMLInputElement>['inputMode']
}) {
  return (
    <label className="block">
      <span className="block text-xs text-gray-400 mb-1">{label}</span>
      <input
        type={inputType}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        inputMode={inputMode}
        className="w-full bg-port-bg border border-port-border rounded px-3 py-2 text-xs text-white focus:outline-none focus:border-port-accent"
      />
    </label>
  )
}

function SelectField({
  label,
  value,
  onChange,
  options,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  options: string[]
}) {
  return (
    <label className="block">
      <span className="block text-xs text-gray-400 mb-1">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full bg-port-bg border border-port-border rounded px-3 py-2 text-xs text-white focus:outline-none focus:border-port-accent"
      >
        {options.map((option) => (
          <option key={option} value={option}>
            {option}
          </option>
        ))}
      </select>
    </label>
  )
}

function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    moving: 'bg-green-900/50 text-green-400',
    idle: 'bg-yellow-900/50 text-yellow-400',
    offline: 'bg-gray-700 text-gray-400',
    alert: 'bg-red-900/50 text-red-400',
    assigned: 'bg-blue-900/50 text-blue-400',
    in_progress: 'bg-amber-900/50 text-amber-400',
    completed: 'bg-green-900/50 text-green-400',
    issued: 'bg-blue-900/50 text-blue-400',
    checked_in: 'bg-cyan-900/50 text-cyan-300',
    loaded: 'bg-amber-900/50 text-amber-400',
    checked_out: 'bg-green-900/50 text-green-400',
    cancelled: 'bg-red-900/50 text-red-400',
    enabled: 'bg-green-900/50 text-green-400',
    disabled: 'bg-gray-700 text-gray-400',
    syncing: 'bg-cyan-900/50 text-cyan-300',
    error: 'bg-red-900/50 text-red-400',
    ready: 'bg-green-900/50 text-green-400',
  }
  return (
    <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${colors[status] || 'bg-gray-700 text-gray-400'}`}>
      {status}
    </span>
  )
}
