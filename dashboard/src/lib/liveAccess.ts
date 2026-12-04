import type { LayerStates, PinOtpState, Status } from '../types.ts'
import { Status as S } from '../types.ts'

export interface StepEvent {
  step: 'pin' | 'face' | 'fingerprint' | 'userid'
  status: 'waiting' | 'pending' | 'ok' | 'fail' | 'normal' | 'duress'
  msg?: string
}

export interface DoorState {
  open: boolean
  duress: boolean
}

export type DoorStates = [DoorState, DoorState, DoorState, DoorState]

export interface LiveAccessState {
  layers: LayerStates
  doors: DoorStates
  statusMessage: string
  alertMessage: string | null
  alertType: 'duress' | 'fail' | null
  liveThreat: Status | null
}

export function initialLiveState(): LiveAccessState {
  return {
    layers: { pinOtp: 'LOCKED', faceId: 'IDLE', fpVault: 'SECURE' },
    doors: [
      { open: false, duress: false },
      { open: false, duress: false },
      { open: false, duress: false },
      { open: false, duress: false },
    ],
    statusMessage: 'Ready — press Start Access',
    alertMessage: null,
    alertType: null,
    liveThreat: null,
  }
}

function closedDoors(): DoorStates {
  return [
    { open: false, duress: false },
    { open: false, duress: false },
    { open: false, duress: false },
    { open: false, duress: false },
  ]
}

export function applyStepEvent(prev: LiveAccessState, event: StepEvent): LiveAccessState {
  const next: LiveAccessState = {
    ...prev,
    layers: { ...prev.layers },
    doors: prev.doors.map((d) => ({ ...d })) as DoorStates,
  }

  const { step, status, msg } = event

  if (step === 'pin') {
    if (status === 'waiting') next.layers.pinOtp = 'OTP_SENT' as PinOtpState
    if (status === 'ok') {
      next.layers.pinOtp = 'VERIFIED'
      next.doors[0] = { open: true, duress: false }
      next.layers.faceId = 'IDLE'
      next.statusMessage = '✓ PIN verified — Lock I open. Face recognition starting...'
    }
    if (status === 'fail') {
      next.layers.pinOtp = 'LOCKED'
      next.alertType = 'fail'
      next.alertMessage = msg || 'Invalid PIN — owner alerted'
      next.liveThreat = S.REJECTED_INVALID_PIN
      next.statusMessage = '✗ Access denied — invalid PIN'
    }
  }

  if (step === 'face') {
    if (status === 'pending') {
      next.statusMessage = 'Lock I open — webcam will open for face scan'
    }
    if (status === 'waiting') {
      next.layers.faceId = 'SCANNING'
      next.statusMessage = msg || '📷 Webcam active — scanning face'
    }
    if (status === 'ok') {
      next.layers.faceId = 'VERIFIED'
      next.doors[1] = { open: true, duress: false }
      next.statusMessage = '✓ Face verified — Lock II open. Place fingerprint.'
    }
    if (status === 'fail') {
      next.layers.faceId = 'FAILED'
      next.alertType = 'fail'
      next.alertMessage = msg || 'Face did not match — owner alerted'
      next.liveThreat = S.REJECTED_FACE_FAILURE
      next.statusMessage = '✗ Access denied — face verification failed'
    }
  }

  if (step === 'fingerprint') {
    if (status === 'pending') {
      next.statusMessage = 'Place fingerprint on sensor'
    }
    if (status === 'normal') {
      next.layers.fpVault = 'UNLOCKED'
      next.doors[2] = { open: true, duress: false }
      next.doors[3] = { open: true, duress: false }
      next.alertMessage = null
      next.alertType = null
      next.liveThreat = S.GRANTED
      next.statusMessage = '✓ Full access granted — all locks open'
    }
    if (status === 'duress') {
      next.layers.fpVault = 'DURESS_HOLD'
      next.doors[2] = { open: true, duress: true }
      next.alertType = 'duress'
      next.alertMessage = msg || 'Emergency alert sent to emergency contact'
      next.liveThreat = S.DURESS_ALERT
      next.statusMessage = '⚠ Duress fingerprint — silent SOS sent'
    }
    if (status === 'fail') {
      next.liveThreat = S.TRESPASS_ABANDONED
      next.statusMessage = '✗ Sequence abandoned'
    }
  }

  return next
}

export function resetLiveState(): LiveAccessState {
  return initialLiveState()
}

export function startAccessState(): LiveAccessState {
  const next = initialLiveState()
  next.layers.pinOtp = 'OTP_SENT'
  next.statusMessage = 'Starting access — enter User ID and PIN on keypad'
  next.liveThreat = null
  return next
}

export { closedDoors }
