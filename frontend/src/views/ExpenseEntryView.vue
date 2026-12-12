<script setup>
// Encoding workspace: scan or type receipts, see their status, fix returned ones.
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiFetch, apiJson } from '../services/api'
import { prepareReceiptUpload } from '../utils/image'
import { useAuthStore } from '../stores/auth'
import { formatPhp, formatDate, FUNDING_LABELS, STATUS_LABELS } from '../utils/format'
import ManualExpenseModal from '../components/ManualExpenseModal.vue'
import ExpenseValidationBanner from '../components/ExpenseValidationBanner.vue'
import ExpenseDetailDrawer from '../components/ExpenseDetailDrawer.vue'
import DriveLinkBadge from '../components/DriveLinkBadge.vue'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const projects = ref([])
const selectedProjectId = ref(null)
const lineItems = ref([])
const expenses = ref([])
const statusFilter = ref('')

const showModal = ref(false)
const editing = ref(null)
const detailId = ref(null)
const lastSaved = ref(null)
const isLoading = ref(false)
const errorMessage = ref('')
const attachInput = ref(null)
const attachFor = ref(null)

const canEncode = computed(() => authStore.hasRole('ENCODER'))
const selectedProject = computed(() => projects.value.find(p => p.id === selectedProjectId.value) || null)
const returnedCount = computed(() => expenses.value.filter(e => e.status === 'RETURNED').length)
const listTotal = computed(() => expenses.value.reduce((sum, e) => sum + Number(e.total_amount || 0), 0))

async function fetchProjects() {
  try {
    projects.value = await apiJson('/api/projects')
    const wanted = Number(route.query.project)
    if (wanted && projects.value.some(p => p.id === wanted)) selectedProjectId.value = wanted
    else if (projects.value.length && !selectedProjectId.value) selectedProjectId.value = projects.value[0].id
  } catch (err) {
    errorMessage.value = 'Failed to load projects.'
  }
}

async function loadProjectData() {
  if (!selectedProjectId.value) return
  isLoading.value = true
  errorMessage.value = ''
  try {
    const q = statusFilter.value ? `?status=${statusFilter.value}&limit=500` : '?limit=500'
    const [items, exp] = await Promise.all([
      apiJson(`/api/projects/${selectedProjectId.value}/line-items`),
      apiJson(`/api/projects/${selectedProjectId.value}/expenses${q}`)
    ])
    lineItems.value = items.items || []
    expenses.value = exp.items || []
  } catch (err) {
    errorMessage.value = err.message || 'Failed to load project expenses and line items.'
  } finally {
    isLoading.value = false
  }
}

watch([selectedProjectId, statusFilter], () => {
  lastSaved.value = null
  if (selectedProjectId.value) loadProjectData()
})

async function handleSaved(result) {
  lastSaved.value = result
  editing.value = null
  await loadProjectData()
}

function openManual() {
  editing.value = null
  showModal.value = true
}

function openEdit(expense) {
  detailId.value = null
  editing.value = expense
  showModal.value = true
}

function goScan() {
  router.push({ path: '/expenses/scan', query: { project: selectedProjectId.value } })
}

function pickPhoto(expense) {
  attachFor.value = expense
  attachInput.value.value = ''
  attachInput.value.click()
}

async function uploadPhoto(event) {
  const picked = event.target.files?.[0]
  if (!picked || !attachFor.value) return
  const fd = new FormData()
  fd.append('file', await prepareReceiptUpload(picked))
  errorMessage.value = ''
  try {
    const res = await apiFetch(`/api/expenses/${attachFor.value.id}/receipts`, { method: 'POST', body: fd })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || 'Upload failed.')
    lastSaved.value = data
    await loadProjectData()
  } catch (err) {
    errorMessage.value = err.message
  } finally {
    attachFor.value = null
  }
}

function liveReceipt(exp) {
  return exp.receipts.find(r => r.storage_status !== 'MISSING') || null
}

function fundingText(exp) {
  if (exp.splits.length <= 1) return FUNDING_LABELS[exp.funding_source] || '—'
  return exp.splits.map(s => `${s.funding_source === 'DOST_REIMBURSABLE' ? 'DOST' : s.funding_source === 'CITU_COUNTERPART' ? 'CIT-U' : 'Personal'} ₱${formatPhp(s.allocated_amount)}`).join(' · ')
}

onMounted(() => {
  const wantedStatus = String(route.query.status || '')
  if (Object.keys(STATUS_LABELS).includes(wantedStatus)) statusFilter.value = wantedStatus
  fetchProjects()
})
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>Expenses</h2>
        <p class="subtitle">Scan or type receipts, then track them through review and liquidation.</p>
      </div>
      <div class="toolbar">
        <select v-model="selectedProjectId" class="select select-inline" :disabled="projects.length === 0" aria-label="Project">
          <option v-for="proj in projects" :key="proj.id" :value="proj.id">{{ proj.project_code }} — {{ proj.title }}</option>
        </select>
        <template v-if="canEncode">
          <button type="button" class="btn btn-primary" @click="goScan" :disabled="!selectedProjectId || lineItems.length === 0">Scan receipt</button>
          <button type="button" class="btn" @click="openManual" :disabled="!selectedProjectId || lineItems.length === 0">Manual entry</button>
        </template>
      </div>
    </div>

    <div v-if="errorMessage" class="alert alert-error">{{ errorMessage }}</div>
    <div v-if="selectedProjectId && lineItems.length === 0 && !isLoading" class="alert alert-warn">
      This project has no line-item budgets yet. Configure line-item budgets before encoding expenses.
    </div>
    <div v-if="canEncode && returnedCount && !statusFilter" class="alert alert-warn returned-alert">
      <span>{{ returnedCount }} {{ returnedCount === 1 ? 'expense was' : 'expenses were' }} returned by the approver. Open each one to read the comment, fix it and resubmit.</span>
      <button type="button" class="btn btn-sm" @click="statusFilter = 'RETURNED'">Show {{ returnedCount }} returned</button>
    </div>

    <ExpenseValidationBanner
      v-if="lastSaved"
      :validation="lastSaved.validation"
      :expense="lastSaved.expense"
      :notices="lastSaved.notices"
    />

    <div class="card">
      <div class="list-head">
        <h3>Recorded expenses</h3>
        <div class="tabs">
          <button v-for="s in ['', 'PENDING_REVIEW', 'RETURNED', 'APPROVED', 'LIQUIDATED', 'REJECTED']" :key="s" type="button"
            class="tab" :class="{ active: statusFilter === s }" @click="statusFilter = s">{{ s ? STATUS_LABELS[s] : 'All' }}</button>
        </div>
      </div>
      <div v-if="isLoading && expenses.length === 0" class="empty">Loading expenses…</div>
      <div v-else-if="expenses.length === 0" class="empty">
        <template v-if="statusFilter">No {{ STATUS_LABELS[statusFilter].toLowerCase() }} expenses in {{ selectedProject?.project_code }}.</template>
        <template v-else>
          <p>No receipts recorded for {{ selectedProject?.project_code || 'this project' }} yet.</p>
          <button v-if="canEncode && lineItems.length" type="button" class="btn btn-primary" @click="goScan">Scan your first receipt</button>
        </template>
      </div>
      <div v-else class="table-wrap" :style="{ opacity: isLoading ? 0.6 : 1 }">
        <table class="data-table">
          <thead>
            <tr>
              <th>Date</th>
              <th class="hide-sm">OR / Invoice</th>
              <th>Vendor</th>
              <th class="hide-sm">Particulars</th>
              <th class="hide-sm">Funding</th>
              <th class="num">Amount (PHP)</th>
              <th class="hide-sm">Receipt</th>
              <th class="hide-sm">Compliance</th>
              <th>Status</th>
              <th class="hide-sm"></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="exp in expenses" :key="exp.id" class="clickable" tabindex="0" @click="detailId = exp.id" @keydown.enter.self="detailId = exp.id">
              <td class="nowrap">{{ formatDate(exp.expense_date) }}</td>
              <td class="hide-sm">{{ exp.or_number || '—' }}</td>
              <td>{{ exp.vendor_name || '(blank)' }}</td>
              <td class="small hide-sm">{{ exp.description || '—' }}</td>
              <td class="small hide-sm">{{ fundingText(exp) }}</td>
              <td class="num">{{ formatPhp(exp.total_amount) }}</td>
              <td class="hide-sm" @click.stop>
                <DriveLinkBadge v-if="exp.receipts.length" :url="liveReceipt(exp)?.gdrive_view_url" :status="(liveReceipt(exp) || exp.receipts[0]).storage_status" />
                <button v-if="canEncode && !liveReceipt(exp) && ['PENDING_REVIEW', 'RETURNED'].includes(exp.status) && exp.encoded_by_id === authStore.user?.id" type="button" class="btn btn-sm" @click="pickPhoto(exp)">Attach photo</button>
                <span v-else-if="!exp.receipts.length" class="muted small">None</span>
              </td>
              <td class="hide-sm">
                <span class="badge" :class="exp.is_valid_receipt ? 'badge-ok' : 'badge-flag'">{{ exp.is_valid_receipt ? 'Compliant' : 'Flagged' }}</span>
              </td>
              <td>
                <span class="badge" :class="`status-${exp.status}`">{{ STATUS_LABELS[exp.status] }}</span>
                <span v-if="!exp.is_valid_receipt" class="badge badge-flag flag-sm">Flagged</span>
              </td>
              <td class="hide-sm" @click.stop>
                <button
                  v-if="canEncode && ['PENDING_REVIEW', 'RETURNED'].includes(exp.status) && exp.encoded_by_id === authStore.user?.id"
                  type="button" class="btn btn-sm" @click="openEdit(exp)"
                >Edit</button>
              </td>
            </tr>
          </tbody>
          <tfoot>
            <tr>
              <td colspan="5" class="hide-sm">{{ expenses.length }} {{ expenses.length === 1 ? 'expense' : 'expenses' }}{{ statusFilter ? ` · ${STATUS_LABELS[statusFilter].toLowerCase()}` : '' }}</td>
              <td colspan="2" class="show-sm">{{ expenses.length }} {{ expenses.length === 1 ? 'expense' : 'expenses' }}</td>
              <td class="num">₱{{ formatPhp(listTotal) }}</td>
              <td colspan="4" class="hide-sm"></td>
              <td colspan="1" class="show-sm"></td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>

    <input ref="attachInput" type="file" accept="image/*,application/pdf" hidden @change="uploadPhoto" />

    <ManualExpenseModal
      :show="showModal"
      :project-id="selectedProjectId"
      :project="selectedProject"
      :line-items="lineItems"
      :expense="editing"
      @close="showModal = false; editing = null"
      @saved="handleSaved"
    />

    <ExpenseDetailDrawer
      v-if="detailId"
      :expense-id="detailId"
      @close="detailId = null"
      @edit="openEdit"
    />
  </div>
</template>

<style scoped>
.list-head { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.6rem; margin-bottom: 0.75rem; }
.list-head h3 { margin: 0; }
.returned-alert { display: flex; justify-content: space-between; align-items: center; gap: var(--s3); flex-wrap: wrap; }
.nowrap { white-space: nowrap; }
tfoot td { padding: 10px 12px; border-top: 1px solid var(--rule-strong); font-weight: 600; font-size: var(--fs-sm); }
.show-sm, .flag-sm { display: none; }
@media (max-width: 640px) {
  .hide-sm { display: none; }
  .show-sm { display: table-cell; }
  .flag-sm { display: inline-block; margin-top: 4px; }
  .card:has(table) { padding-left: var(--s3); padding-right: var(--s3); }
  table th, table td { padding-left: 6px; padding-right: 6px; }
  table th, table td.nowrap:not(.num) { white-space: normal; }
  table .badge { white-space: normal; text-align: center; }
}
.empty p { margin: 0 0 var(--s3); }
</style>
