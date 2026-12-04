import { IconDialpad, IconScan, IconFingerprint } from '@tabler/icons-react'
import type { FaceIdState, FpVaultState, LayerStates, PinOtpState } from '../types.ts'

interface LayerConfig {
  label: string
  icon: React.ReactNode
  states: Record<string, { label: string; color: string }>
}

const LAYERS: { key: keyof LayerStates; config: LayerConfig }[] = [
  {
    key: 'pinOtp',
    config: {
      label: 'Layer 1: PIN / OTP',
      icon: <IconDialpad size={28} stroke={1.5} />,
      states: {
        LOCKED: { label: 'LOCKED', color: 'text-(--color-scarlet)' },
        OTP_SENT: { label: 'OTP SENT', color: 'text-(--color-amber)' },
        VERIFIED: { label: 'VERIFIED', color: 'text-(--color-green)' },
      },
    },
  },
  {
    key: 'faceId',
    config: {
      label: 'Layer 2: OpenCV Face ID',
      icon: <IconScan size={28} stroke={1.5} />,
      states: {
        IDLE: { label: 'IDLE', color: 'text-(--color-text-muted)' },
        SCANNING: { label: 'SCANNING', color: 'text-(--color-blue)' },
        VERIFIED: { label: 'VERIFIED', color: 'text-(--color-green)' },
        FAILED: { label: 'FAILED', color: 'text-(--color-scarlet)' },
      },
    },
  },
  {
    key: 'fpVault',
    config: {
      label: 'Layer 3: Fingerprint Vault',
      icon: <IconFingerprint size={28} stroke={1.5} />,
      states: {
        SECURE: { label: 'SECURE', color: 'text-(--color-green)' },
        UNLOCKED: { label: 'UNLOCKED', color: 'text-(--color-blue)' },
        DURESS_HOLD: { label: 'DURESS HOLD', color: 'text-(--color-scarlet)' },
      },
    },
  },
]

function borderColorForState(state: PinOtpState | FaceIdState | FpVaultState): string {
  if (state === 'LOCKED' || state === 'FAILED' || state === 'DURESS_HOLD') {
    return 'border-(--color-scarlet)'
  }
  if (state === 'OTP_SENT' || state === 'SCANNING' || state === 'UNLOCKED') {
    return 'border-(--color-blue)'
  }
  return 'border-(--color-green)'
}

export function LayerStatusCards({ states }: { states: LayerStates }) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
      {LAYERS.map(({ key, config }) => {
        const state = states[key]
        const meta = config.states[state]
        return (
          <div
            key={key}
            className={[
              'relative overflow-hidden bg-(--color-slate) border-l-4 p-5',
              'shadow-sm',
              borderColorForState(state),
            ].join(' ')}
          >
            <div className="flex items-center gap-3 mb-3 text-(--color-text-main)">
              <span className="text-(--color-text-muted)">{config.icon}</span>
              <span className="text-xs uppercase tracking-widest text-(--color-text-muted)">
                {config.label}
              </span>
            </div>

            <div className="flex items-end justify-between">
              <span className={`text-3xl font-bold font-heading ${meta.color}`}>
                {meta.label}
              </span>

              {key === 'faceId' && state === 'SCANNING' && (
                <div className="absolute inset-0 pointer-events-none scan-line opacity-30" />
              )}
              {key === 'fpVault' && state === 'DURESS_HOLD' && (
                <span className="absolute top-3 right-3 w-2 h-2 rounded-full bg-(--color-scarlet) animate-ping" />
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
