import { useEffect, useState } from 'react'
import {
  IconDashboard,
  IconFileText,
  IconSettings,
  IconUsers,
} from '@tabler/icons-react'

const RAIL_ITEMS = [
  { icon: <IconDashboard size={22} />, label: 'Dashboard', active: true },
  { icon: <IconFileText size={22} />, label: 'Logs', active: false },
  { icon: <IconUsers size={22} />, label: 'Users', active: false },
  { icon: <IconSettings size={22} />, label: 'Settings', active: false },
]

function DigitalClock() {
  const [time, setTime] = useState(new Date())

  useEffect(() => {
    const id = setInterval(() => setTime(new Date()), 1000)
    return () => clearInterval(id)
  }, [])

  return (
    <span className="font-mono-data text-sm text-(--color-text-muted)">
      {time.toLocaleString('en-GB', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
      })}
    </span>
  )
}

export function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex flex-1 min-h-0">
      <nav className="w-14 shrink-0 bg-(--color-slate) border-r border-(--color-slate-light) flex flex-col items-center py-4 gap-4">
        {RAIL_ITEMS.map((item, idx) => (
          <button
            key={idx}
            type="button"
            title={item.label}
            className={[
              'w-9 h-9 flex items-center justify-center transition-colors',
              item.active
                ? 'bg-(--color-blue)/15 text-(--color-blue)'
                : 'text-(--color-text-muted) hover:text-(--color-text-main) hover:bg-(--color-slate-light)',
            ].join(' ')}
          >
            {item.icon}
          </button>
        ))}
      </nav>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-(--color-slate) border-b border-(--color-slate-light) flex items-center justify-between px-6 shrink-0">
          <div className="flex items-center gap-3">
            <span className="w-2 h-2 rounded-full bg-(--color-green) animate-pulse" />
            <h1 className="text-base font-semibold tracking-wide text-(--color-text-main)">
              Vault Command // Live
            </h1>
          </div>
          <DigitalClock />
        </header>

        <main className="flex-1 overflow-auto p-6 bg-(--color-ink) bg-grid-texture">
          {children}
        </main>
      </div>
    </div>
  )
}
