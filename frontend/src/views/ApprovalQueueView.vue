<script setup>
// UC-4.3 review queue: filter tabs, receipt + details drawer, batch approval of compliant items.
import { ref, computed, onMounted, watch } from 'vue'
import { apiJson } from '../services/api'
import { useRoute } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { formatPhp, formatDate, formatAge, FUNDING_LABELS, STATUS_LABELS } from '../utils/format'
import ExpenseDetailDrawer from '../components/ExpenseDetailDrawer.vue'

const route = useRoute()
const authStore = useAuthStore()
const projects = ref([])
const projectId = ref('')
const status = ref('PENDING_REVIEW')
const items = ref([])
const counts = ref({})
const selected = ref([])
const detailId = ref(null)
const loading = ref(false)
const error = ref('')
const notice = ref('')

const selectable = computed(() => items.value.filter(e => e.status === 'PENDING_REVIEW' && e.is_valid_receipt && e.encoded_by_id !== authStore.user?.id))
// Waiting since the last submission (an edit after a return resets the clock), oldest first
function waitingSince(e) {
  return e.updated_at || e.created_at
}
const rows = computed(() => [...items.value].sort((a, b) => new Date(waitingSince(a)) - new Date(waitingSince(b))))
const selectedTotal = computed(() => items.value.filter(e => selected.value.includes(e.id)).reduce((sum, e) => sum + Number(e.total_amount || 0), 0))
const EMPTY_TEXT = {
  PENDING_REVIEW: 'Nothing waiting for you. Resubmitted expenses come back here.',
  RETURNED: 'No expenses are with encoders for revision.',
  APPROVED: 'No approved expenses waiting for a liquidation report.',
  REJECTED: 'No rejected expenses.',
  LIQUIDATED: 'No expenses liquidated yet.'
}
// Next expense this approver can still review, after the open one in the oldest-first list
const reviewable = computed(() => rows.value.filter(e => e.status === 'PENDING_REVIEW' && e.encoded_by_id !== authStore.user?.id))
function nextAfter(id) {
  const list = reviewable.value
  const i = list.findIndex(e => e.id === id)
  return (i === -1 ? list.find(e => e.id !== id) : list[i + 1]) || null
}
const hasNext = computed(() => !!detailId.value && !!nextAfter(detailId.value))
function onDone(id, action) {
  const next = nextAfter(id)
  if (next) { detailId.value = next.id; return }
  detailId.value = null
  notice.value = `Expense #${id} ${{ approve: 'approved', return: 'returned for revision', reject: 'rejected' }[action] || 'updated'}. No more expenses are waiting for you.`
}
const allSelected = computed(() => selectable.value.length > 0 && selectable.value.every(e => selected.value.includes(e.id)))

async function load() {
  loading.value = true
  error.value = ''
  try {
    const q = new URLSearchParams({ status: status.value })
    if (projectId.value) q.set('project_id', projectId.value)
    const data = await apiJson(`/api/approvals?${q}`)
    items.value = data.items
    counts.value = data.counts
    selected.value = selected.value.filter(id => items.value.some(e => e.id === id))
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  const wantedStatus = String(route.query.status || '')
  if (['PENDING_REVIEW', 'RETURNED', 'APPROVED', 'REJECTED', 'LIQUIDATED'].includes(wantedStatus)) status.value = wantedStatus
  try {
    projects.value = await apiJson('/api/projects')
    const wanted = Number(route.query.project)
    if (wanted && projects.value.some(p => p.id === wanted)) projectId.value = wanted
  } catch { /* list stays empty */ }
  load()
})
watch([status, projectId], () => { selected.value = []; load() })

function projectCode(id) {
  return projects.value.find(p => p.id === id)?.project_code || `#${id}`
}

function toggleAll() {
  selected.value = allSelected.value ? [] : selectable.value.map(e => e.id)
}

async function batchApprove() {
  notice.value = ''
  error.value = ''
  try {
    const data = await apiJson('/api/approvals/batch-approve', { method: 'POST', body: JSON.stringify({ expense_ids: selected.value }) })
    notice.value = `${data.approved} approved` + (data.skipped ? `, ${data.skipped} skipped (${data.results.filter(r => !r.ok).map(r => `#${r.expense_id}: ${r.detail}`).join('; ')})` : '.')
    selected.value = []
    load()
  } catch (e) {
    error.value = e.message
  }
}

function fundingText(exp) {
  if (exp.splits.length <= 1) return FUNDING_LABELS[exp.funding_source] || '—'
  return 'Split: ' + exp.splits.map(s => `${s.funding_source === 'DOST_REIMBURSABLE' ? 'DOST' : s.funding_source === 'CITU_COUNTERPART' ? 'CIT-U' : 'Personal'} ₱${formatPhp(s.allocated_amount)}`).join(' · ')
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>Review queue</h2>
        <p class="subtitle">Open an expense to see its receipt, compliance checks and splits, then approve, return or reject it.</p>
      </div>
      <div class="toolbar">
        <select v-model="projectId" class="select select-inline" aria-label="Project">
          <option value="">All projects</option>
          <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.project_code }} — {{ p.title }}</option>
        </select>
      </div>
    </div>

    <div class="tabs">
      <button v-for="s in ['PENDING_REVIEW', 'RETURNED', 'APPROVED', 'REJECTED', 'LIQUIDATED']" :key="s" type="button"
        class="tab" :class="{ active: status === s }" @click="status = s">
        {{ STATUS_LABELS[s] }} ({{ counts[s] || 0 }})
      </button>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div v-if="notice" class="alert alert-ok">{{ notice }}</div>

    <div class="card">
      <div v-if="status === 'PENDING_REVIEW' && selectable.length" class="toolbar mb-md">
        <button type="button" class="btn btn-primary" :disabled="!selected.length" @click="batchApprove">{{ selected.length ? `Approve ${selected.length} · ₱${formatPhp(selectedTotal)}` : 'Approve selected' }}</button>
        <span class="small muted">Only compliant expenses encoded by someone else can be batch-approved; flagged ones need an individual override.</span>
      </div>
      <div v-if="loading && !items.length" class="empty">Loading…</div>
      <div v-else-if="!items.length" class="empty">{{ EMPTY_TEXT[status] }}</div>
      <div v-else class="table-wrap" :style="{ opacity: loading ? 0.6 : 1 }">
        <table class="data-table">
          <thead>
            <tr>
              <th v-if="status === 'PENDING_REVIEW'"><input type="checkbox" :checked="allSelected" @change="toggleAll" aria-label="Select all compliant" /></th>
              <th v-if="!projectId">Project</th>
              <th>Date</th>
              <th>Vendor</th>
              <th class="hide-sm">Particulars</th>
              <th class="hide-sm">OR / Invoice</th>
              <th class="hide-sm">Funding</th>
              <th class="num">Amount (PHP)</th>
              <th>Compliance</th>
              <th class="hide-sm">Encoded by</th>
              <th v-if="status === 'PENDING_REVIEW'" class="hide-sm">Waiting</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="e in rows" :key="e.id" class="clickable" tabindex="0" :class="{ selected: selected.includes(e.id) }" @click="detailId = e.id" @keydown.enter.self="detailId = e.id">
              <td v-if="status === 'PENDING_REVIEW'" @click.stop>
                <input type="checkbox" :value="e.id" v-model="selected" :disabled="!selectable.includes(e)" :aria-label="`Select expense ${e.id}`" />
              </td>
              <td v-if="!projectId" class="nowrap">{{ projectCode(e.project_id) }}</td>
              <td class="nowrap">{{ formatDate(e.expense_date) }}</td>
              <td>{{ e.vendor_name || '(blank)' }}</td>
              <td class="small particulars hide-sm">{{ e.description || '—' }}</td>
              <td class="hide-sm">{{ e.or_number || '—' }}</td>
              <td class="small hide-sm">{{ fundingText(e) }}<span v-if="e.splits.some(s => s.is_overridden)" class="badge badge-warn ml-sm">Override</span></td>
              <td class="num">{{ formatPhp(e.total_amount) }}</td>
              <td>
                <span class="badge" :class="e.is_valid_receipt ? 'badge-ok' : 'badge-flag'">{{ e.is_valid_receipt ? 'Compliant' : 'Flagged' }}</span>
                <span v-if="!e.receipts.length" class="badge badge-warn ml-sm">No photo</span>
              </td>
              <td class="small hide-sm">{{ e.encoded_by_name }}</td>
              <td v-if="status === 'PENDING_REVIEW'" class="small nowrap hide-sm" :title="`Submitted ${formatDate(waitingSince(e))}`">{{ formatAge(waitingSince(e)) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <ExpenseDetailDrawer v-if="detailId" :expense-id="detailId" review :has-next="hasNext" @close="detailId = null" @changed="load" @done="onDone" />
  </div>
</template>

<style scoped>
.mb-md { margin-bottom: 0.6rem; }
.ml-sm { margin-left: 0.3rem; }
.nowrap { white-space: nowrap; }
.particulars { max-width: 18rem; }
@media (max-width: 640px) {
  .hide-sm { display: none; }
  .card:has(> .table-wrap), .card:has(table) { padding-left: var(--s3); padding-right: var(--s3); }
  table th, table td { padding-left: 6px; padding-right: 6px; }
  table th, table td.nowrap:not(.num) { white-space: normal; }
}
</style>
