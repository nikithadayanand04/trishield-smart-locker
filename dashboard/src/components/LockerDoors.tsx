import type { DoorStates } from '../lib/liveAccess.ts'

const DOOR_LABELS = ['PIN', 'FACE', 'FINGER', 'SECURE'] as const

export function LockerDoors({ doors }: { doors: DoorStates }) {
  return (
    <div className="bg-(--color-slate) border border-(--color-slate-light) p-5">
      <div className="text-xs uppercase tracking-widest text-(--color-text-muted) mb-4">
        Physical Lock State
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {doors.map((door, i) => (
          <div
            key={i}
            className={[
              'relative h-28 border flex flex-col items-center justify-center gap-1 transition-all duration-500',
              door.open
                ? door.duress
                  ? 'border-(--color-scarlet) bg-(--color-scarlet)/10 shadow-[0_0_12px_rgba(255,60,60,0.25)]'
                  : 'border-(--color-green)/50 bg-(--color-green)/5'
                : 'border-(--color-slate-light) bg-(--color-ink)',
            ].join(' ')}
          >
            <span className="text-[10px] text-(--color-text-muted) tracking-wider">
              LOCK {String.fromCharCode(73 + i)}
            </span>
            <span className="text-2xl">{door.open ? (door.duress ? '⚠️' : '🔓') : '🔒'}</span>
            <span className="text-[10px] uppercase text-(--color-text-muted)">
              {DOOR_LABELS[i]}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}
