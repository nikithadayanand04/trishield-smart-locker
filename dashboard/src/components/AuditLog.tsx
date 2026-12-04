import { useMemo, useState } from 'react'
import { IconSearch, IconRefresh } from '@tabler/icons-react'
import type { AccessLog, FilterStatus } from '../types.ts'
import { Status } from '../types.ts'
import { duressLabel, formatTimestamp, passFailLabel } from '../lib/formatters.ts'
import { filterLogs } from '../lib/mockData.ts'

const FILTER_OPTIONS: { value: FilterStatus; label: string }[] = [
  { value: 'GRANTED', label: 'GRANTED' },
  { value: 'REJECTED', label: 'REJECTED' },
  { value: 'DURESS', label: 'DURESS' },
]

function statusPillClass(status: Status): string {
  if (status === Status.GRANTED) {
    return 'bg-(--color-green)/15 text-(--color-green) border-(--color-green)/40'
  }
  if (status === Status.DURESS_ALERT) {
    return 'bg-(--color-scarlet)/15 text-(--color-scarlet) border-(--color-scarlet)/40 animate-pulse'
  }
  return 'bg-(--color-amber)/10 text-(--color-amber) border-(--color-amber)/40'
}

export function AuditLog({
  logs,
  onRefresh,
}: {
  logs: AccessLog[]
  onRefresh: () => void
}) {
  const [search, setSearch] = useState('')
  const [activeFilters, setActiveFilters] = useState<FilterStatus[]>(['GRANTED', 'DURESS'])

  const filtered = useMemo(
    () => filterLogs(logs, search, activeFilters),
    [logs, search, activeFilters]
  )

  const toggleFilter = (value: FilterStatus) => {
    setActiveFilters((prev) =>
      prev.includes(value) ? prev.filter((v) => v !== value) : [...prev, value]
    )
  }

  return (
    <div className="bg-(--color-slate) border border-(--color-slate-light) p-4 h-full flex flex-col">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold text-(--color-text-main)">Historical Audit Logs</h3>
        <button
          type="button"
          onClick={onRefresh}
          className="flex items-center gap-2 px-3 py-1.5 text-xs uppercase tracking-wider border border-(--color-slate-light) text-(--color-text-muted) hover:text-(--color-text-main) hover:border-(--color-text-muted) transition-colors"
        >
          <IconRefresh size={14} />
          Refresh
        </button>
      </div>

      <div className="flex flex-col md:flex-row gap-3 mb-4">
        <div className="relative flex-1">
          <IconSearch
            size={16}
            className="absolute left-3 top-1/2 -translate-y-1/2 text-(--color-text-muted)"
          />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="search logs_"
            className="w-full bg-(--color-ink) border border-(--color-slate-light) pl-9 pr-3 py-2 text-sm font-mono-data text-(--color-text-main) placeholder:text-(--color-text-muted)/50 focus:outline-hidden focus:border-(--color-blue)"
          />
        </div>

        <div className="flex flex-wrap gap-2">
          {FILTER_OPTIONS.map((opt) => {
            const active = activeFilters.includes(opt.value)
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => toggleFilter(opt.value)}
                className={[
                  'px-3 py-1.5 text-xs font-mono-data uppercase tracking-wider border transition-colors',
                  active
                    ? 'bg-(--color-blue)/15 border-(--color-blue) text-(--color-blue)'
                    : 'bg-transparent border-(--color-slate-light) text-(--color-text-muted) hover:text-(--color-text-main)',
                ].join(' ')}
              >
                {opt.label}
              </button>
            )
          })}
        </div>
      </div>

      <div className="overflow-auto flex-1 border border-(--color-slate-light)">
        <table className="w-full text-left border-collapse">
          <thead className="sticky top-0 bg-(--color-slate) z-10">
            <tr className="border-b border-(--color-slate-light)">
              <th className="px-3 py-2 text-xs uppercase tracking-wider text-(--color-text-muted) font-mono-data">Timestamp</th>
              <th className="px-3 py-2 text-xs uppercase tracking-wider text-(--color-text-muted) font-mono-data">User ID</th>
              <th className="px-3 py-2 text-xs uppercase tracking-wider text-(--color-text-muted) font-mono-data text-center">PIN</th>
              <th className="px-3 py-2 text-xs uppercase tracking-wider text-(--color-text-muted) font-mono-data text-center">Face</th>
              <th className="px-3 py-2 text-xs uppercase tracking-wider text-(--color-text-muted) font-mono-data text-center">FP</th>
              <th className="px-3 py-2 text-xs uppercase tracking-wider text-(--color-text-muted) font-mono-data text-center">Duress</th>
              <th className="px-3 py-2 text-xs uppercase tracking-wider text-(--color-text-muted) font-mono-data">Final Status</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((log) => (
              <tr
                key={log.id}
                className="border-b border-(--color-slate-light)/50 hover:bg-(--color-slate-light)/40 transition-colors"
              >
                <td className="px-3 py-2 text-sm font-mono-data text-(--color-text-main)">
                  {formatTimestamp(log.timestamp)}
                </td>
                <td className="px-3 py-2 text-sm font-mono-data text-(--color-text-main)">{log.userId}</td>
                <td className="px-3 py-2 text-xs font-mono-data text-center text-(--color-text-muted)">
                  {passFailLabel(log.pinOk)}
                </td>
                <td className="px-3 py-2 text-xs font-mono-data text-center text-(--color-text-muted)">
                  {passFailLabel(log.faceOk)}
                </td>
                <td className="px-3 py-2 text-xs font-mono-data text-center text-(--color-text-muted)">
                  {passFailLabel(log.fpOk)}
                </td>
                <td className="px-3 py-2 text-xs font-mono-data text-center text-(--color-scarlet)">
                  {duressLabel(log.duressActive)}
                </td>
                <td className="px-3 py-2">
                  <span
                    className={[
                      'inline-block px-2 py-0.5 text-xs font-mono-data uppercase tracking-wide border',
                      statusPillClass(log.status),
                    ].join(' ')}
                  >
                    {log.status}
                  </span>
                </td>
              </tr>
            ))}
            {filtered.length === 0 && (
              <tr>
                <td colSpan={7} className="px-3 py-8 text-center text-sm text-(--color-text-muted) font-mono-data">
                  No matching log records found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
