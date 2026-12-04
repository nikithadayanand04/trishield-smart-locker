import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts'
import type { AccessLog } from '../types.ts'
import { Status } from '../types.ts'

const COLORS = {
  granted: '#00ff40',
  rejected: '#ffbf00',
  duress: '#ff2400',
}

export function SecurityAnalytics({ logs }: { logs: AccessLog[] }) {
  const granted = logs.filter((l) => l.status === Status.GRANTED).length
  const duress = logs.filter((l) => l.status === Status.DURESS_ALERT).length
  const rejected = logs.length - granted - duress
  const successRate = logs.length ? (granted / logs.length) * 100 : 0

  const data = [
    { name: 'Granted', value: granted, key: 'granted' },
    { name: 'Rejected / Trespass', value: rejected, key: 'rejected' },
    { name: 'Duress', value: duress, key: 'duress' },
  ].filter((d) => d.value > 0)

  return (
    <div className="bg-(--color-slate) border border-(--color-slate-light) p-4 h-full flex flex-col">
      <h3 className="text-lg font-semibold text-(--color-text-main) mb-4">Security Health Analytics</h3>

      <div className="relative flex-1 min-h-[220px]">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="value"
              nameKey="name"
              innerRadius="70%"
              outerRadius="90%"
              stroke="none"
              paddingAngle={2}
              animationBegin={200}
              animationDuration={800}
            >
              {data.map((entry) => (
                <Cell key={entry.key} fill={COLORS[entry.key as keyof typeof COLORS]} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={{
                backgroundColor: '#131824',
                border: '1px solid #1c2333',
                color: '#e5e7eb',
                fontFamily: "'IBM Plex Mono', monospace",
                fontSize: 12,
              }}
              itemStyle={{ color: '#e5e7eb' }}
            />
          </PieChart>
        </ResponsiveContainer>

        <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
          <span className="text-3xl font-bold text-(--color-text-main)">{successRate.toFixed(1)}%</span>
          <span className="text-xs uppercase tracking-wider text-(--color-text-muted)">Success Rate</span>
        </div>
      </div>

      <div className="mt-4 space-y-2 border-t border-(--color-slate-light) pt-4">
        <MetricRow label="Total Attempts" value={logs.length} />
        <MetricRow label="Success Rate" value={`${successRate.toFixed(1)}%`} />
        <MetricRow label="Critical Events" value={duress} highlight={duress > 0} />
      </div>
    </div>
  )
}

function MetricRow({
  label,
  value,
  highlight = false,
}: {
  label: string
  value: string | number
  highlight?: boolean
}) {
  return (
    <div className="flex items-center justify-between text-sm">
      <span className="text-(--color-text-muted)">{label}</span>
      <span
        className={[
          'font-mono-data font-semibold',
          highlight ? 'text-(--color-scarlet)' : 'text-(--color-text-main)',
        ].join(' ')}
      >
        {value}
      </span>
    </div>
  )
}
