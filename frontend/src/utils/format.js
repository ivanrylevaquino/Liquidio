export function formatPhp(val) {
  return Number(val || 0).toLocaleString('en-PH', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  })
}

export function formatCompactPhp(val) {
  const n = Number(val || 0)
  if (Math.abs(n) >= 1e6) return `${(n / 1e6).toFixed(n % 1e6 === 0 ? 0 : 1)}M`
  if (Math.abs(n) >= 1e4) return `${Math.round(n / 1e3)}K`
  return n.toLocaleString('en-PH', { maximumFractionDigits: 0 })
}

export function formatDateTime(val) {
  if (!val) return ''
  const d = new Date(val)
  return d.toLocaleString('en-PH', { year: 'numeric', month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

export const FUNDING_LABELS = {
  DOST_REIMBURSABLE: 'DOST Reimbursable',
  CITU_COUNTERPART: 'CIT-U Counterpart',
  NON_REIMBURSABLE: 'Personal (not claimed)',
  SPLIT: 'Split'
}

export const STATUS_LABELS = {
  PENDING_REVIEW: 'Pending review',
  APPROVED: 'Approved',
  RETURNED: 'Returned',
  REJECTED: 'Rejected',
  LIQUIDATED: 'Liquidated'
}

export function todayIso() {
  const d = new Date()
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 10)
}

// Display date as "11 Dec 2026". Accepts "YYYY-MM-DD" (read as a local date) or any timestamp.
export function formatDate(val) {
  if (!val) return ''
  const d = typeof val === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(val) ? new Date(`${val}T00:00:00`) : new Date(val)
  if (Number.isNaN(d.getTime())) return String(val)
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

// Whole days since a timestamp: "today", "1 day", "4 days".
export function daysSince(val, now = new Date()) {
  if (!val) return null
  const t = new Date(val).getTime()
  if (Number.isNaN(t)) return null
  return Math.max(0, Math.floor((now.getTime() - t) / 86400000))
}

export function formatAge(val, now = new Date()) {
  const n = daysSince(val, now)
  if (n === null) return '—'
  return n === 0 ? 'today' : n === 1 ? '1 day' : `${n} days`
}
