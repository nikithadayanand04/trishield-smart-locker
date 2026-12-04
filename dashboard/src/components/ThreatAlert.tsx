import { IconAlertHexagon, IconShield } from '@tabler/icons-react'
import { Status } from '../types.ts'

export function ThreatAlert({ status }: { status: Status | null }) {
  if (!status) {
    return (
      <div className="flex items-center gap-3 border border-(--color-green)/30 bg-(--color-green)/5 px-4 py-3 text-(--color-green)">
        <IconShield size={22} />
        <span className="font-mono-data text-sm tracking-wide">All perimeters secure.</span>
      </div>
    )
  }

  if (status === Status.DURESS_ALERT) {
    return (
      <div className="pulse-glow border border-(--color-scarlet) bg-(--color-scarlet)/10 px-5 py-4">
        <div className="flex items-center justify-center gap-3 text-(--color-scarlet)">
          <IconAlertHexagon size={28} />
          <span className="text-lg md:text-xl font-bold tracking-wide text-center">
            CRITICAL THREAT: Vault Opened Under Duress! Silent SOS SMS Routed to Emergency Number.
          </span>
        </div>
      </div>
    )
  }

  if (
    status === Status.REJECTED_INVALID_PIN ||
    status === Status.REJECTED_FACE_FAILURE ||
    status === Status.TRESPASS_ABANDONED
  ) {
    let layer = 'Unknown Layer'
    if (status === Status.REJECTED_INVALID_PIN) layer = 'PIN / OTP Layer'
    if (status === Status.REJECTED_FACE_FAILURE) layer = 'Face ID Layer'
    if (status === Status.TRESPASS_ABANDONED) layer = 'Entry Sequence'

    return (
      <div className="border border-(--color-amber)/50 hazard-stripes px-5 py-4">
        <div className="flex items-center justify-center gap-3 text-(--color-amber)">
          <IconShield size={26} />
          <span className="text-base md:text-lg font-semibold tracking-wide text-center">
            TRESPASS WARNING: Unauthorized tampering detected at {layer}. Owner Alerted.
          </span>
        </div>
      </div>
    )
  }

  return (
    <div className="flex items-center gap-3 border border-(--color-green)/30 bg-(--color-green)/5 px-4 py-3 text-(--color-green)">
      <IconShield size={22} />
      <span className="font-mono-data text-sm tracking-wide">All perimeters secure.</span>
    </div>
  )
}
