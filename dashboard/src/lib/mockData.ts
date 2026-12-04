import type { AccessLog, FaceIdState, FpVaultState, LayerStates, PinOtpState } from '../types.ts'
import { Status } from '../types.ts'

const USER_POOL = ['admin', 'user_01', 'user_02', 'user_03', 'user_04', 'guest']
const MOCK_LOG_ROWS = 250

function randomChoice<T>(items: T[]): T {
  return items[Math.floor(Math.random() * items.length)]
}

export function generateMockLogs(rows: number = MOCK_LOG_ROWS, seed: number = 42): AccessLog[] {
  // Simple seeded random so the dashboard is reproducible out of the box.
  let s = seed
  const rnd = () => {
    s = (s * 9301 + 49297) % 233280
    return s / 233280
  }

  const statuses = Object.values(Status)
  const statusWeights = [0.55, 0.12, 0.1, 0.08, 0.1, 0.05]

  const weightedStatus = () => {
    const r = rnd()
    let cumulative = 0
    for (let i = 0; i < statuses.length; i++) {
      cumulative += statusWeights[i]
      if (r <= cumulative) return statuses[i]
    }
    return statuses[statuses.length - 1]
  }

  const now = new Date()
  const records: AccessLog[] = []

  for (let i = 0; i < rows; i++) {
    // Spread events over the last 7 days, biased toward recent activity.
    const lambda = 1 / (3600 * 24)
    let offsetSeconds = -Math.log(rnd()) / lambda
    offsetSeconds = Math.min(offsetSeconds, 7 * 24 * 3600)
    const timestamp = new Date(now.getTime() - offsetSeconds * 1000)

    const status = weightedStatus()
    let pinOk: boolean
    let faceOk: boolean
    let fpOk: boolean
    let duressActive: boolean

    switch (status) {
      case Status.GRANTED:
        pinOk = true
        faceOk = true
        fpOk = true
        duressActive = false
        break
      case Status.DURESS_ALERT:
        pinOk = true
        faceOk = true
        fpOk = true
        duressActive = true
        break
      case Status.REJECTED_INVALID_PIN:
        pinOk = false
        faceOk = rnd() > 0.5
        fpOk = rnd() > 0.5
        duressActive = false
        break
      case Status.REJECTED_FACE_FAILURE:
        pinOk = true
        faceOk = false
        fpOk = rnd() > 0.5
        duressActive = false
        break
      case Status.REJECTED_FP_FAILURE:
        pinOk = true
        faceOk = true
        fpOk = false
        duressActive = false
        break
      default: // TRESPASS_ABANDONED
        pinOk = rnd() > 0.5
        faceOk = false
        fpOk = false
        duressActive = false
    }

    records.push({
      id: `log-${i}`,
      timestamp,
      userId: randomChoice(USER_POOL),
      pinOk,
      faceOk,
      fpOk,
      duressActive,
      status,
    })
  }

  return records.sort((a, b) => b.timestamp.getTime() - a.timestamp.getTime())
}

export function deriveLayerStates(latest: AccessLog | null): LayerStates {
  if (!latest) {
    return {
      pinOtp: 'LOCKED',
      faceId: 'IDLE',
      fpVault: 'SECURE',
    }
  }

  // Layer 1: PIN / OTP
  let pinOtp: PinOtpState
  if (latest.status === Status.DURESS_ALERT || latest.pinOk) {
    pinOtp = 'VERIFIED'
  } else if (
    latest.status === Status.REJECTED_INVALID_PIN ||
    latest.status === Status.TRESPASS_ABANDONED
  ) {
    pinOtp = 'LOCKED'
  } else {
    pinOtp = 'OTP_SENT'
  }

  // Layer 2: Face ID
  let faceId: FaceIdState
  if (latest.status === Status.GRANTED || latest.faceOk) {
    faceId = 'VERIFIED'
  } else if (latest.status === Status.REJECTED_FACE_FAILURE) {
    faceId = 'FAILED'
  } else if (latest.status === Status.REJECTED_INVALID_PIN) {
    faceId = 'IDLE'
  } else {
    faceId = 'SCANNING'
  }

  // Layer 3: Fingerprint Vault
  let fpVault: FpVaultState
  if (latest.duressActive) {
    fpVault = 'DURESS_HOLD'
  } else if (latest.status === Status.GRANTED || latest.fpOk) {
    fpVault = 'UNLOCKED'
  } else {
    fpVault = 'SECURE'
  }

  return { pinOtp, faceId, fpVault }
}

export function filterLogs(
  logs: AccessLog[],
  search: string,
  filters: string[]
): AccessLog[] {
  let result = logs

  if (filters.length > 0) {
    result = result.filter((log) => {
      if (filters.includes('GRANTED') && log.status === Status.GRANTED) return true
      if (filters.includes('DURESS') && log.status === Status.DURESS_ALERT) return true
      if (
        filters.includes('REJECTED') &&
        log.status !== Status.GRANTED &&
        log.status !== Status.DURESS_ALERT
      )
        return true
      return false
    })
  }

  if (search.trim()) {
    const term = search.toLowerCase()
    result = result.filter(
      (log) =>
        log.userId.toLowerCase().includes(term) ||
        log.status.toLowerCase().includes(term)
    )
  }

  return result
}
