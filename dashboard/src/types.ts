export const Status = {
  GRANTED: 'GRANTED',
  REJECTED_INVALID_PIN: 'REJECTED_INVALID_PIN',
  REJECTED_FACE_FAILURE: 'REJECTED_FACE_FAILURE',
  REJECTED_FP_FAILURE: 'REJECTED_FP_FAILURE',
  TRESPASS_ABANDONED: 'TRESPASS_ABANDONED',
  DURESS_ALERT: 'DURESS_ALERT',
} as const

export type Status = (typeof Status)[keyof typeof Status]

export type PinOtpState = 'LOCKED' | 'OTP_SENT' | 'VERIFIED'
export type FaceIdState = 'IDLE' | 'SCANNING' | 'VERIFIED' | 'FAILED'
export type FpVaultState = 'SECURE' | 'UNLOCKED' | 'DURESS_HOLD'

export interface AccessLog {
  id: string
  timestamp: Date
  userId: string
  pinOk: boolean
  faceOk: boolean
  fpOk: boolean
  duressActive: boolean
  status: Status
}

export interface LayerStates {
  pinOtp: PinOtpState
  faceId: FaceIdState
  fpVault: FpVaultState
}

export type FilterStatus = 'GRANTED' | 'REJECTED' | 'DURESS'
