<script setup>
// UC-4.3 detail drawer: receipt image, OCR/validation results, splits, history,
// and Approve / Return / Reject for reviewers.
import { ref, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { apiJson } from '../services/api'
import { useAuthStore } from '../stores/auth'
import { formatPhp, formatDate, formatDateTime, FUNDING_LABELS } from '../utils/format'
import ReceiptViewer from './ReceiptViewer.vue'
import ReceiptComplianceCard from './ReceiptComplianceCard.vue'
import DriveLinkBadge from './DriveLinkBadge.vue'

const props = defineProps({
  expenseId: { type: Number, default: null },
  review: { type: Boolean, default: false },
  // true when the queue has another expense to open after this one
  hasNext: { type: Boolean, default: false }
})
const emit = defineEmits(['close', 'changed', 'edit', 'done'])
const authStore = useAuthStore()

const expense = ref(null)
const history = ref([])
const loading = ref(false)
const error = ref('')
const comment = ref('')
const overrideReason = ref('')
const busy = ref(false)
const receiptIndex = ref(0)
const confirmingReject = ref(false)
const titleEl = ref(null)
const drawerEl = ref(null)
let opener = null

function focusTitle() { nextTick(() => titleEl.value?.focus()) }
// Escape closes the drawer; capture + stopImmediatePropagation keeps App.vue's mobile-menu handler from also firing
function onEscape(e) {
  if (e.key === 'Tab') return trapTab(e)
  if (e.key !== 'Escape') return
  e.stopImmediatePropagation()
  emit('close')
}
// Keep Tab / Shift+Tab inside the open panel (aria-modal)
const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
function trapTab(e) {
  const root = drawerEl.value
  if (!root) return
  const items = [...root.querySelectorAll(FOCUSABLE)].filter(el => el.offsetParent !== null)
  if (!items.length) return
  const first = items[0], last = items[items.length - 1]
  const inside = root.contains(document.activeElement)
  if (e.shiftKey && (document.activeElement === first || !inside)) { e.preventDefault(); last.focus() }
  else if (!e.shiftKey && (document.activeElement === last || !inside)) { e.preventDefault(); first.focus() }
}
onMounted(() => {
  opener = document.activeElement
  window.addEventListener('keydown', onEscape, true)
  focusTitle()
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onEscape, true)
  if (opener && document.contains(opener) && typeof opener.focus === 'function') opener.focus()
})

const receipt = computed(() => expense.value?.receipts?.[receiptIndex.value] || null)
const canReview = computed(() =>
  props.review && authStore.hasRole('APPROVER') && expense.value?.status === 'PENDING_REVIEW' && expense.value?.encoded_by_id !== authStore.user?.id
)
// Recorded -> Review -> Liquidated, with the review step flagged when returned or rejected
const statusPath = computed(() => {
  const st = expense.value?.status
  const review = { label: 'Review', note: '', state: 'todo' }
  const last = { label: 'Liquidated', note: '', state: 'todo' }
  if (st === 'PENDING_REVIEW') { review.state = 'current'; review.note = 'Waiting for review' }
  else if (st === 'APPROVED') { review.state = 'current'; review.note = 'Approved' }
  else if (st === 'LIQUIDATED') { review.state = 'done'; last.state = 'current' }
  else if (st === 'RETURNED') { review.state = 'warn'; review.note = 'Returned for revision' }
  else if (st === 'REJECTED') { review.state = 'bad'; review.note = 'Rejected'; last.state = 'off'; last.note = 'Not liquidated' }
  if (st === 'RETURNED' || st === 'REJECTED') review.comment = expense.value.review_comment || ''
  return [{ label: 'Recorded', note: '', state: 'done' }, review, last]
})
const ownExpense = computed(() => expense.value?.encoded_by_id === authStore.user?.id)
// Title the drawer by what the reviewer recognises on paper: vendor, amount, OR number
const title = computed(() => {
  const e = expense.value
  if (!e || !e.vendor_name) return `Expense #${props.expenseId}`
  return [e.vendor_name, `₱${formatPhp(e.total_amount)}`, e.or_number ? `OR ${e.or_number}` : null].filter(Boolean).join(' · ')
})
const PAYOR_LABELS = { INSTITUTION: 'billed to CIT-U', PERSONAL: 'billed to a person', BLANK: 'payor left blank' }

async function load() {
  if (!props.expenseId) return
  loading.value = true
  error.value = ''
  comment.value = ''
  overrideReason.value = ''
  receiptIndex.value = 0
  confirmingReject.value = false
  try {
    expense.value = await apiJson(`/api/expenses/${props.expenseId}`)
    const h = await apiJson(`/api/expenses/${props.expenseId}/history`)
    history.value = h.items
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
    focusTitle()
  }
}
watch(() => props.expenseId, load, { immediate: true })

async function act(action) {
  confirmingReject.value = false
  error.value = ''
  busy.value = true
  try {
    let body
    if (action === 'approve') {
      body = { comment: comment.value || null, override_reason: expense.value.is_valid_receipt ? null : overrideReason.value }
    } else {
      if (comment.value.trim().length < 3) throw new Error('Please write a comment for the encoder (at least 3 characters).')
      body = { comment: comment.value }
    }
    expense.value = await apiJson(`/api/expenses/${props.expenseId}/${action}`, { method: 'POST', body: JSON.stringify(body) })
    const id = props.expenseId
    try {
      const h = await apiJson(`/api/expenses/${id}/history`)
      if (props.expenseId === id) history.value = h.items
    } catch { /* history is optional; the action already succeeded */ }
    emit('changed', expense.value)
    emit('done', id, action)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

function describe(log) {
  const d = log.details || {}
  switch (log.action_type) {
    case 'EXPENSE_CREATED': return `${d.entry_mode === 'OCR' ? 'Recorded from a scanned receipt' : d.entry_mode === 'UPLOAD' ? 'Recorded with a receipt photo' : 'Recorded by hand'} — ₱${formatPhp(d.total_amount)}${d.overridden ? ', classification overridden' : ''}`
    case 'EXPENSE_UPDATED': return `Edited after ${d.previous_status === 'RETURNED' ? 'return' : 'review'}`
    case 'EXPENSE_SPLIT': return `Split into ${(d.splits || []).length} portions`
    case 'EXPENSE_APPROVED': return `Approved${d.comment ? ` — “${d.comment}”` : ''}`
    case 'EXPENSE_RETURNED': return `Returned — “${d.comment}”`
    case 'EXPENSE_REJECTED': return `Rejected — “${d.comment}”`
    case 'RECEIPT_INVALID_OVERRIDE': return `Flagged receipt overridden — “${d.reason}”`
    case 'RECEIPT_ATTACHED': return `Receipt photo attached (${d.file_name})`
    default: return log.action_type
  }
}
</script>

<template>
  <div class="drawer-backdrop" @click.self="emit('close')">
    <aside ref="drawerEl" class="drawer" role="dialog" aria-modal="true" aria-label="Expense details">
      <div class="head">
        <h3 ref="titleEl" tabindex="-1">{{ title }}</h3>
        <button type="button" class="icon-btn" @click="emit('close')" aria-label="Close">&times;</button>
      </div>
      <div v-if="error" class="alert alert-error">{{ error }}</div>
      <div v-if="loading && !expense" class="empty">Loading…</div>

      <template v-if="expense">
        <div class="cols">
          <div class="card">
            <div class="toolbar" v-if="expense.receipts.length > 1">
              <button v-for="(r, i) in expense.receipts" :key="r.id" type="button" class="tab" :class="{ active: i === receiptIndex }" @click="receiptIndex = i">Receipt {{ i + 1 }}</button>
            </div>
            <ReceiptViewer
              v-if="receipt"
              :receipt-id="receipt.id"
              :drive-url="receipt.gdrive_view_url"
              :file-name="receipt.file_name"
              height="440px"
            />
            <div v-else class="empty">No receipt image attached.</div>
            <div v-if="receipt" class="mt-sm"><DriveLinkBadge :url="receipt.gdrive_view_url" :status="receipt.storage_status" /></div>
          </div>

          <div class="card">
            <div class="toolbar mb-md">
              <span class="badge" :class="expense.is_valid_receipt ? 'badge-ok' : 'badge-flag'">{{ expense.is_valid_receipt ? 'Compliant' : 'Flagged' }}</span>
              <span v-if="expense.invalid_override_reason" class="badge badge-warn">Override approved</span>
            </div>
            <ol class="status-path" aria-label="Expense status">
              <li v-for="step in statusPath" :key="step.label" class="sp-step" :class="`sp-${step.state}`">
                <span class="sp-label">{{ step.label }}</span>
                <span v-if="step.note" class="sp-note">{{ step.note }}</span>
                <span v-if="step.comment" class="sp-note">{{ step.comment }}</span>
              </li>
            </ol>
            <dl class="kv">
              <dt>Date</dt><dd>{{ formatDate(expense.expense_date) }}</dd>
              <dt>Total</dt><dd><strong>₱{{ formatPhp(expense.total_amount) }}</strong></dd>
              <dt>OR / invoice</dt><dd>{{ expense.or_number || '—' }}</dd>
              <dt>Vendor</dt><dd>{{ expense.vendor_name || '(blank)' }}</dd>
              <dt>TIN</dt><dd>{{ expense.vendor_tin || '—' }}</dd>
              <dt>Address</dt><dd>{{ expense.vendor_address || '—' }}</dd>
              <dt>Payor</dt><dd>{{ expense.payor_name || '(blank)' }} · {{ PAYOR_LABELS[expense.payor_type] || expense.payor_type }}</dd>
              <dt>Particulars</dt><dd>{{ expense.description || '—' }}</dd>
              <dt>Paper file</dt><dd>{{ expense.paper_file_ref || '—' }}</dd>
              <dt>Encoded by</dt><dd>{{ expense.encoded_by_name }} · {{ formatDateTime(expense.created_at) }}</dd>
              <dt v-if="expense.approved_by_name">Reviewed by</dt><dd v-if="expense.approved_by_name">{{ expense.approved_by_name }} · {{ formatDateTime(expense.reviewed_at) }}</dd>
              <dt v-if="expense.review_comment">Comment</dt><dd v-if="expense.review_comment">{{ expense.review_comment }}</dd>
              <dt v-if="expense.invalid_override_reason">Override</dt><dd v-if="expense.invalid_override_reason">{{ expense.invalid_override_reason }}</dd>
            </dl>
          </div>
        </div>

        <div class="card">
          <h3>Funding allocation</h3>
          <table class="data-table">
            <thead><tr><th>Source</th><th>Line item</th><th class="num">Amount</th><th>Rule override</th></tr></thead>
            <tbody>
              <tr v-for="s in expense.splits" :key="s.id">
                <td>{{ FUNDING_LABELS[s.funding_source] }}</td>
                <td>{{ s.line_item_code ? `${s.line_item_code} — ${s.line_item_name}` : '—' }}</td>
                <td class="num">₱{{ formatPhp(s.allocated_amount) }}</td>
                <td>
                  <span v-if="s.is_overridden" class="small"><span class="badge badge-warn">Overridden</span> {{ s.override_reason }}</span>
                  <span v-else class="muted small">—</span>
                </td>
              </tr>
            </tbody>
          </table>
          <p v-if="expense.suggested_funding_source" class="small muted mt-sm">
            Suggested by charging rule: {{ FUNDING_LABELS[expense.suggested_funding_source] }}
          </p>
        </div>

        <div class="card" v-if="expense.validation">
          <ReceiptComplianceCard :checks="expense.validation.checks || {}" title="Compliance checks at encoding" />
          <div v-if="expense.validation.errors.length" class="alert alert-error mt-sm">
            <ul><li v-for="(e, i) in expense.validation.errors" :key="i">{{ e }}</li></ul>
          </div>
          <div v-if="expense.validation.warnings.length" class="alert alert-warn mt-sm">
            <ul><li v-for="(w, i) in expense.validation.warnings" :key="i">{{ w }}</li></ul>
          </div>
        </div>

        <div v-if="review && expense.status === 'PENDING_REVIEW' && ownExpense" class="alert alert-info">
          You encoded this expense, so another approver must review it.
        </div>
        <div v-if="!review && ['PENDING_REVIEW', 'RETURNED'].includes(expense.status) && ownExpense && authStore.hasRole('ENCODER')" class="toolbar">
          <button type="button" class="btn btn-primary" @click="emit('edit', expense)">Edit expense</button>
        </div>

        <div class="card">
          <h3>History</h3>
          <ul class="history">
            <li v-for="h in history" :key="h.id">
              <span class="small muted">{{ formatDateTime(h.timestamp) }}</span>
              <span>{{ describe(h) }}</span>
              <span class="small muted">{{ h.full_name || 'system' }}</span>
            </li>
          </ul>
        </div>

        <section v-if="canReview" class="review-bar" aria-label="Review this expense">
          <div class="form-group">
            <label for="rv-comment">Comment for the encoder <span class="muted">(required to return or reject)</span></label>
            <textarea id="rv-comment" class="textarea" rows="2" v-model="comment" :disabled="busy"></textarea>
          </div>
          <div v-if="!expense.is_valid_receipt" class="form-group mt-sm">
            <label for="rv-override">Why approve a flagged receipt? <span class="muted">(at least 10 characters)</span></label>
            <textarea id="rv-override" class="textarea" rows="2" v-model="overrideReason" :disabled="busy"></textarea>
          </div>
          <div class="toolbar mt-md">
            <button type="button" class="btn btn-primary" :disabled="busy || (!expense.is_valid_receipt && overrideReason.trim().length < 10)" @click="act('approve')">{{ hasNext ? 'Approve and next' : 'Approve' }}</button>
            <button type="button" class="btn" :disabled="busy" @click="act('return')">Return for revision</button>
            <button v-if="!confirmingReject" type="button" class="btn btn-reject" :disabled="busy" @click="confirmingReject = true">Reject</button>
            <div v-else class="reject-confirm" role="alert">
              <span>Reject for good? This can't be undone.</span>
              <button type="button" class="btn btn-danger" :disabled="busy" @click="act('reject')">Yes, reject</button>
              <button type="button" class="btn" :disabled="busy" @click="confirmingReject = false">Cancel</button>
            </div>
          </div>
        </section>
      </template>
    </aside>
  </div>
</template>

<style scoped>
.status-path { list-style: none; margin: 0 0 var(--s3); padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(6.5rem, 1fr)); gap: var(--s2); }
.sp-step { min-width: 0; display: flex; flex-direction: column; gap: 2px; padding: 6px 14px; border-radius: 16px; border: 1px solid var(--rule-strong); background: var(--paper); font-size: var(--fs-sm); color: var(--ink-2); }
.sp-label { font-weight: 600; }
.sp-note { font-size: var(--fs-xs); color: var(--muted); }
.sp-done { background: var(--ok-tint); border-color: var(--ok-tint); color: var(--ok); }
.sp-done .sp-note { color: inherit; }
.sp-current { background: var(--maroon); border-color: var(--maroon); color: #fff; }
.sp-current .sp-note { color: #F6E7E3; }
.sp-warn { background: var(--warn-tint); border-color: var(--warn-tint); color: var(--warn); }
.sp-bad { background: var(--bad-tint); border-color: var(--bad-tint); color: var(--bad); }
.sp-warn .sp-note, .sp-bad .sp-note { color: inherit; }
.sp-todo, .sp-off { color: var(--muted); }
.sp-off { opacity: 0.7; }
.head { display: flex; justify-content: space-between; align-items: center; }
.head h3 { color: var(--ink); font-size: 1.125rem; font-weight: 600; margin: 0; }
.review-bar {
  position: sticky; bottom: -20px; z-index: 1; margin: 0 -1.25rem; padding: var(--s4) 1.25rem;
  background: var(--paper); border-top: 1px solid var(--rule-strong); box-shadow: 0 -4px 12px rgba(40, 20, 15, .06);
}
.btn-reject { background: transparent; border-color: transparent; color: var(--bad); margin-left: auto; }
.btn-reject:hover:not(:disabled) { background: var(--bad-tint); }
.reject-confirm { margin-left: auto; display: flex; align-items: center; flex-wrap: wrap; gap: var(--s2); font-size: var(--fs-sm); color: var(--bad); font-weight: 600; }
.btn-danger { background: var(--bad); border-color: var(--bad); color: #fff; }
.btn-danger:hover:not(:disabled) { filter: brightness(0.92); }
.head h3:focus { outline: none; }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 0.9rem; }
.history { list-style: none; display: flex; flex-direction: column; gap: 0.4rem; font-size: 0.85rem; }
.history li { display: grid; grid-template-columns: 150px 1fr auto; gap: 0.6rem; }
@media (max-width: 760px) { .cols { grid-template-columns: 1fr; } .history li { grid-template-columns: 1fr; } }
.mt-sm { margin-top: 0.5rem; }
.mt-md { margin-top: 0.7rem; }
.mb-md { margin-bottom: 0.6rem; }
</style>
