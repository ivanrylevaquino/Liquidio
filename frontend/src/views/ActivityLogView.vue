<script setup>
// UC-4.3 searchable, filterable, read-only audit trail
import { ref, onMounted, watch } from 'vue'
import { apiJson } from '../services/api'
import { formatDateTime } from '../utils/format'

const items = ref([])
const total = ref(0)
const actionTypes = ref([])
const users = ref([])
const filters = ref({ action_type: '', entity_name: '', user_id: '', q: '', date_from: '', date_to: '' })
const page = ref(0)
const pageSize = 50
const loading = ref(false)
const error = ref('')
const expanded = ref(null)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const q = new URLSearchParams({ skip: String(page.value * pageSize), limit: String(pageSize) })
    for (const [k, v] of Object.entries(filters.value)) {
      if (!v) continue
      if (k === 'date_from') q.set(k, `${v}T00:00:00`)
      else if (k === 'date_to') q.set(k, `${v}T23:59:59`)
      else q.set(k, v)
    }
    const data = await apiJson(`/api/activity-logs?${q}`)
    items.value = data.items
    total.value = data.total
    actionTypes.value = data.action_types
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

let timer = null
watch(filters, () => {
  clearTimeout(timer)
  timer = setTimeout(() => { page.value = 0; load() }, 300)
}, { deep: true })
watch(page, load)

onMounted(async () => {
  try { users.value = await apiJson('/api/users') } catch { /* optional filter */ }
  load()
})

function summary(details) {
  if (!details || typeof details !== 'object') return String(details ?? '')
  const keys = ['project_id', 'report_number', 'total_amount', 'vendor_name', 'comment', 'reason', 'field', 'format', 'username', 'target_username', 'keyword', 'source']
  return keys.filter(k => details[k] !== undefined && details[k] !== null).map(k => `${k.replace(/_/g, ' ')}: ${details[k]}`).join(' · ')
}

// Plain wording for the stored action and table codes
const ACTION_LABELS = {
  PROJECT_CREATE: 'Project created', USER_CREATE: 'User created', USER_DEACTIVATE: 'User deactivated',
  USER_ROLE_CHANGED: 'User role changed', LOGIN_SUCCESS: 'Signed in', LOGIN_FAILED: 'Sign-in failed', LOGIN_LOCKED: 'Sign-in locked',
  RECEIPT_INVALID_OVERRIDE: 'Flagged receipt approved with a reason', OCR_FIELD_CORRECTED: 'Scanned field corrected',
  RECEIPT_ARCHIVE_FAILED: 'Receipt upload to Drive failed', RECEIPT_ARCHIVED: 'Receipt saved to Drive',
  SUS_SUBMITTED: 'Usability survey answered', BASELINES_UPDATED: 'Before/after times updated', INSIGHTS_GENERATED: 'Report summary written',
  BUDGET_LINE_CREATED: 'Line item added', BUDGET_LINE_UPDATED: 'Line item changed', CLASSIFICATION_OVERRIDDEN: 'Funding suggestion overridden',
  ENCODING_STARTED: 'Started recording an expense', REPORT_STARTED: 'Opened the report screen'
}
function actionLabel(code) {
  if (!code) return ''
  if (ACTION_LABELS[code]) return ACTION_LABELS[code]
  const t = code.toLowerCase().replace(/_/g, ' ')
  return t.charAt(0).toUpperCase() + t.slice(1)
}
const RECORD_TYPES = { expenses: 'Expenses', split_allocations: 'Funding splits', receipt_images: 'Receipt images', liquidation_reports: 'Form 3-A reports', line_item_budgets: 'Line-item budgets', projects: 'Projects', users: 'Users', classification_rules: 'Charging rules', sus_responses: 'Survey answers' }
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>Activity log</h2>
        <p class="subtitle">Every login, entry, edit, approval and report. Entries cannot be changed.</p>
      </div>
    </div>

    <div class="card">
      <div class="form-grid">
        <div class="form-group">
          <label for="al-action">Action</label>
          <select id="al-action" class="select" v-model="filters.action_type">
            <option value="">All actions</option>
            <option v-for="a in actionTypes" :key="a" :value="a">{{ actionLabel(a) }}</option>
          </select>
        </div>
        <div class="form-group">
          <label for="al-entity">Record type</label>
          <select id="al-entity" class="select" v-model="filters.entity_name">
            <option value="">All</option>
            <option v-for="(label, e) in RECORD_TYPES" :key="e" :value="e">{{ label }}</option>
          </select>
        </div>
        <div class="form-group">
          <label for="al-user">User</label>
          <select id="al-user" class="select" v-model="filters.user_id">
            <option value="">Anyone</option>
            <option v-for="u in users" :key="u.id" :value="u.id">{{ u.full_name }} ({{ u.username }})</option>
          </select>
        </div>
        <div class="form-group">
          <label for="al-from">From</label>
          <input id="al-from" class="input" type="date" v-model="filters.date_from" />
        </div>
        <div class="form-group">
          <label for="al-to">To</label>
          <input id="al-to" class="input" type="date" v-model="filters.date_to" />
        </div>
        <div class="form-group">
          <label for="al-q">Search details</label>
          <input id="al-q" class="input" v-model="filters.q" placeholder="vendor, OR number, comment…" />
        </div>
      </div>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>
    <div class="card">
      <div class="small muted mb-sm">{{ total }} entries</div>
      <div class="table-wrap" :style="{ opacity: loading ? 0.6 : 1 }">
        <table class="data-table">
          <thead><tr><th>Time</th><th>User</th><th>Action</th><th>Record</th><th>Details</th><th>IP</th></tr></thead>
          <tbody>
            <template v-for="log in items" :key="log.id">
              <tr class="clickable" @click="expanded = expanded === log.id ? null : log.id">
                <td class="small">{{ formatDateTime(log.timestamp) }}</td>
                <td class="small">{{ log.full_name || log.username || 'system' }}</td>
                <td><span class="badge badge-maroon" :title="log.action_type">{{ actionLabel(log.action_type) }}</span></td>
                <td class="small">{{ RECORD_TYPES[log.entity_name] || log.entity_name }}{{ log.entity_id ? ` #${log.entity_id}` : '' }}</td>
                <td class="small">{{ summary(log.details) }}</td>
                <td class="small muted">{{ log.ip_address || '—' }}</td>
              </tr>
              <tr v-if="expanded === log.id">
                <td colspan="6"><pre class="json">{{ JSON.stringify(log.details, null, 2) }}</pre></td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <div class="toolbar toolbar-end">
        <button type="button" class="btn btn-sm" :disabled="page === 0" @click="page--">Previous</button>
        <span class="small">Page {{ page + 1 }} of {{ Math.max(1, Math.ceil(total / pageSize)) }}</span>
        <button type="button" class="btn btn-sm" :disabled="(page + 1) * pageSize >= total" @click="page++">Next</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.json { white-space: pre-wrap; font-size: 0.75rem; background: #f8fafc; padding: 0.6rem; border-radius: 6px; max-height: 320px; overflow: auto; }
.mb-sm { margin-bottom: 0.5rem; }
.toolbar-end { margin-top: 0.7rem; justify-content: flex-end; }
</style>
