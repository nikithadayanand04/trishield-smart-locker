export function formatTimestamp(date: Date): string {
  return date.toLocaleString('en-GB', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  })
}

export function passFailLabel(ok: boolean): string {
  return ok ? 'PASS' : 'FAIL'
}

export function duressLabel(active: boolean): string {
  return active ? 'ACTIVE' : '—'
}
