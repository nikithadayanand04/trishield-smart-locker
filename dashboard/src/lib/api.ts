import type { AccessLog } from '../types.ts'
import { Status } from '../types.ts'

interface AuditRow {
  timestamp?: string
  user_id?: string
  pin_passed?: boolean
  face_passed?: boolean
  fingerprint_passed?: boolean
  duress?: boolean
  status?: string
}

export async function fetchAuditLog(): Promise<AccessLog[]> {
  const res = await fetch('/audit_log')
  if (!res.ok) throw new Error('Failed to load audit log')
  const rows: AuditRow[] = await res.json()
  return rows.map((row, i) => ({
    id: `log-${row.timestamp ?? i}`,
    timestamp: new Date(row.timestamp ?? Date.now()),
    userId: row.user_id ?? '-',
    pinOk: Boolean(row.pin_passed),
    faceOk: Boolean(row.face_passed),
    fpOk: Boolean(row.fingerprint_passed),
    duressActive: Boolean(row.duress),
    status: (row.status as AccessLog['status']) ?? Status.TRESPASS_ABANDONED,
  }))
}
