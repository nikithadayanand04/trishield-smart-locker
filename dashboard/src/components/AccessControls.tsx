import { IconPlayerPlay, IconRefresh } from '@tabler/icons-react'

export function AccessControls({
  connected,
  statusMessage,
  alertMessage,
  alertType,
  onStart,
  onReset,
}: {
  connected: boolean
  statusMessage: string
  alertMessage: string | null
  alertType: 'duress' | 'fail' | null
  onStart: () => void
  onReset: () => void
}) {
  return (
    <div className="bg-(--color-slate) border border-(--color-slate-light) p-4 space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={onStart}
          className="flex items-center gap-2 px-4 py-2 bg-(--color-blue) text-white text-sm font-semibold uppercase tracking-wider hover:bg-(--color-blue)/90 transition-colors"
        >
          <IconPlayerPlay size={16} />
          Start Access
        </button>
        <button
          type="button"
          onClick={onReset}
          className="flex items-center gap-2 px-4 py-2 border border-(--color-slate-light) text-(--color-text-muted) text-sm uppercase tracking-wider hover:text-(--color-text-main) hover:border-(--color-text-muted) transition-colors"
        >
          <IconRefresh size={16} />
          Reset
        </button>
        <span
          className={[
            'text-xs font-mono-data uppercase tracking-wider',
            connected ? 'text-(--color-green)' : 'text-(--color-amber)',
          ].join(' ')}
        >
          {connected ? '● Hardware bridge connected' : '○ Waiting for server.py'}
        </span>
      </div>

      {alertMessage && (
        <div
          className={[
            'px-4 py-3 text-sm font-semibold border',
            alertType === 'duress'
              ? 'border-(--color-scarlet) bg-(--color-scarlet)/10 text-(--color-scarlet)'
              : 'border-(--color-amber) bg-(--color-amber)/10 text-(--color-amber)',
          ].join(' ')}
        >
          {alertMessage}
        </div>
      )}

      <div className="text-sm font-mono-data text-(--color-text-muted) border border-(--color-slate-light) px-3 py-2">
        {statusMessage}
      </div>
    </div>
  )
}
