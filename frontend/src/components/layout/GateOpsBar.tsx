import { useTrackingStore } from '../../store/useTrackingStore'

function formatCount(value: number | null | undefined) {
  return value == null || Number.isNaN(value) ? '-' : value.toLocaleString()
}

function formatPercent(value: number | null | undefined) {
  if (value == null || Number.isNaN(value)) return '-'
  const normalized = Math.abs(value) <= 1 ? value * 100 : value
  return `${normalized.toFixed(normalized >= 10 ? 0 : 1)}%`
}

function Metric({
  label,
  value,
  tone,
}: {
  label: string
  value: string
  tone: string
}) {
  return (
    <div className={`min-w-0 rounded-md border border-port-border bg-port-bg/70 px-3 py-1.5 ${tone}`}>
      <div className="text-[10px] uppercase tracking-[0.18em] text-gray-500">{label}</div>
      <div className="text-sm font-semibold text-white leading-tight truncate">{value}</div>
    </div>
  )
}

export default function GateOpsBar() {
  const kpis = useTrackingStore((s) => s.kpis)

  const queue = kpis?.gate_queue_count ?? kpis?.gate_queue_length
  const throughput = kpis?.gate_throughput_per_hour ?? kpis?.gate_throughput_vehicles_per_hour
  const adherence = kpis?.slot_adherence_pct ?? kpis?.gate_slot_adherence_pct
  const wait = kpis?.avg_gate_wait_min ?? kpis?.gate_avg_wait_min

  return (
    <div className="h-11 bg-port-panel border-b border-port-border px-3 flex items-center gap-3 shrink-0">
      <div className="flex items-center gap-2 shrink-0">
        <div className="w-2 h-2 rounded-full bg-port-accent animate-pulse" />
        <div>
          <div className="text-[10px] uppercase tracking-[0.24em] text-gray-500">Gate Ops</div>
          <div className="text-xs font-semibold text-white">Queue intelligence</div>
        </div>
      </div>

      <div className="grid grid-cols-3 xl:grid-cols-4 gap-2 flex-1 min-w-0">
        <Metric label="Queue" value={formatCount(queue)} tone="shadow-[inset_0_0_0_1px_rgba(59,130,246,0.15)]" />
        <Metric
          label="Throughput / hr"
          value={throughput == null || Number.isNaN(throughput) ? '-' : `${throughput.toFixed(0)} veh`}
          tone="shadow-[inset_0_0_0_1px_rgba(16,185,129,0.15)]"
        />
        <Metric
          label="Slot adherence"
          value={formatPercent(adherence)}
          tone="shadow-[inset_0_0_0_1px_rgba(245,158,11,0.15)]"
        />
        <div className="hidden xl:block">
          <Metric
            label="Avg wait"
            value={wait == null || Number.isNaN(wait) ? '-' : `${wait.toFixed(1)} min`}
            tone="shadow-[inset_0_0_0_1px_rgba(168,85,247,0.15)]"
          />
        </div>
      </div>
    </div>
  )
}
