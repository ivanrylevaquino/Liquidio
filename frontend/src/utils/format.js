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
