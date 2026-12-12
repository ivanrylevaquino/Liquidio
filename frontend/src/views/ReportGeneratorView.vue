<script setup>
// UC-4.1 / SDD LiquidationReportGenerator: tick approved expenses for a period and compile DOST Form 3-A.
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { apiJson, downloadFile, startKpiTimer } from '../services/api'
import { useAuthStore } from '../stores/auth'
import { formatPhp, formatDate, formatDateTime } from '../utils/format'

const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()
// Administrators view reports; staff encoders and the project head generate and export them
const canGenerate = computed(() => authStore.hasRole('ENCODER', 'APPROVER'))
const projects = ref([])
const projectId = ref(null)
const periodStart = ref('')
const periodEnd = ref('')
const eligible = ref([])
const selected = ref([])
const reports = ref([])
const loading = ref(false)
const generating = ref(false)
const error = ref('')
const startedAt = ref(null)
const confirming = ref(false)

const project = computed(() => projects.value.find(p => p.id === projectId.value) || null)
const chosen = computed(() => eligible.value.filter(e => selected.value.includes(e.expense_id)))
const totalDost = computed(() => chosen.value.reduce((s, e) => s + Number(e.dost_amount), 0))
const totalCitu = computed(() => chosen.value.reduce((s, e) => s + Number(e.citu_amount), 0))
const problems = computed(() => chosen.value.filter(e => !e.compliant))
const compliant = computed(() => eligible.value.filter(e => e.compliant))
const allSelected = computed(() => compliant.value.length > 0 && compliant.value.every(e => selected.value.includes(e.expense_id)))

function defaultPeriod() {
  const now = new Date()
  const first = new Date(now.getFullYear(), now.getMonth() - 2, 1)
  const iso = d => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
  periodStart.value = project.value && iso(first) < project.value.start_date ? project.value.start_date : iso(first)
  periodEnd.value = iso(now)
}

async function loadReports() {
  if (!projectId.value) return
  reports.value = await apiJson(`/api/projects/${projectId.value}/reports`)
}

async function loadEligible() {
  if (!canGenerate.value) return
  if (!projectId.value || !periodStart.value || !periodEnd.value) return
  loading.value = true
  error.value = ''
  try {
    const data = await apiJson(`/api/projects/${projectId.value}/reports/eligible?period_start=${periodStart.value}&period_end=${periodEnd.value}`)
    eligible.value = data.items
    selected.value = data.items.filter(e => e.compliant).map(e => e.expense_id)
  } catch (e) {
    error.value = e.message
    eligible.value = []
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  try {
    projects.value = await apiJson('/api/projects')
    const wanted = Number(route.query.project)
    projectId.value = projects.value.some(p => p.id === wanted) ? wanted : projects.value[0]?.id ?? null
  } catch (e) {
    error.value = e.message
  }
})

watch(projectId, async () => {
  defaultPeriod()
  if (!canGenerate.value) { await loadReports(); return }
  startedAt.value = await startKpiTimer('REPORT_STARTED', projectId.value)
  await Promise.all([loadReports(), loadEligible()])
})
watch([periodStart, periodEnd], loadEligible)

function toggleAll() {
  selected.value = allSelected.value ? [] : compliant.value.map(e => e.expense_id)
}

async function generate() {
  confirming.value = false
  generating.value = true
  error.value = ''
  try {
    const report = await apiJson(`/api/projects/${projectId.value}/reports`, {
      method: 'POST',
      body: JSON.stringify({
        period_start: periodStart.value,
        period_end: periodEnd.value,
        expense_ids: selected.value,
        report_started_at: startedAt.value
      })
    })
    router.push(`/reports/${report.summary.id}`)
  } catch (e) {
    error.value = e.message
  } finally {
    generating.value = false
  }
}

async function download(report, format) {
  try {
    await downloadFile(`/api/reports/${report.id}/export?format=${format}`, `${report.report_number}.${format}`)
  } catch (e) {
    error.value = e.message
  }
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>Liquidation reports</h2>
        <p class="subtitle">Select approved expenses for a period and compile DOST Form 3-A.</p>
      </div>
      <select v-model="projectId" class="select select-inline" aria-label="Project">
        <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.project_code }} — {{ p.title }}</option>
      </select>
    </div>

    <div v-if="error" class="alert alert-error">{{ error }}</div>

    <div v-if="canGenerate" class="card">
      <div class="toolbar">
        <div class="form-group">
          <label for="rp-start">Period start</label>
          <input id="rp-start" class="input" type="date" v-model="periodStart" />
        </div>
        <div class="form-group">
          <label for="rp-end">Period end</label>
          <input id="rp-end" class="input" type="date" v-model="periodEnd" />
        </div>
      </div>
    </div>

    <div v-if="!canGenerate" class="alert alert-info">Form 3-A reports are generated by the staff encoder or the project head. You can view them below.</div>

    <div v-if="canGenerate" class="card">
      <h3>Approved expenses not yet liquidated</h3>
      <div v-if="loading && !eligible.length" class="empty">Loading…</div>
      <div v-else-if="!eligible.length" class="empty">No approved expenses in this period.</div>
      <div v-else class="table-wrap" :style="{ opacity: loading ? 0.6 : 1 }">
        <table class="data-table">
          <thead>
            <tr>
              <th><input type="checkbox" :checked="allSelected" @change="toggleAll" aria-label="Select all compliant" /></th>
              <th>Date</th>
              <th>Vendor</th>
              <th>OR #</th>
              <th>Category</th>
              <th class="num">DOST claim (PHP)</th>
              <th class="num">CIT-U (PHP)</th>
              <th>GDrive link</th>
              <th>Compliance</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="e in eligible" :key="e.expense_id" :class="{ selected: selected.includes(e.expense_id) }">
              <td><input type="checkbox" :value="e.expense_id" v-model="selected" :aria-label="`Include expense ${e.expense_id}`" /></td>
              <td class="nowrap">{{ formatDate(e.expense_date) }}</td>
              <td>{{ e.vendor_name || '(blank)' }}<div class="small muted">{{ e.description }}</div></td>
              <td>{{ e.or_number || '—' }}</td>
              <td>{{ e.line_items }}</td>
              <td class="num">{{ formatPhp(e.dost_amount) }}</td>
              <td class="num">{{ formatPhp(e.citu_amount) }}</td>
              <td>
                <a v-if="e.drive_url" :href="e.drive_url" target="_blank" rel="noopener noreferrer" class="small">Open ↗</a>
                <span v-else class="small muted">{{ e.receipt_ids.length ? 'Not on Drive yet' : 'No receipt' }}</span>
              </td>
              <td>
                <span v-if="e.compliant" class="badge badge-ok">{{ e.invalid_override_reason ? 'Override approved' : 'Compliant' }}</span>
                <span v-else class="badge badge-flag" :title="e.problems.join('; ')">{{ e.problems[0] }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="problems.length" class="alert alert-error mt-md">
        Deselect these items or get an approver override first:
        <ul><li v-for="p in problems" :key="p.expense_id">{{ p.vendor_name || 'No vendor' }}{{ p.or_number ? `, OR ${p.or_number}` : '' }} ({{ formatDate(p.expense_date) }}) — {{ p.problems.join('; ') }}</li></ul>
      </div>

      <div class="summary-bar">
        <span>{{ chosen.length }} {{ chosen.length === 1 ? 'expense' : 'expenses' }}</span>
        <span>DOST claim <strong>₱{{ formatPhp(totalDost) }}</strong></span>
        <span>CIT-U annex <strong>₱{{ formatPhp(totalCitu) }}</strong></span>
        <button type="button" class="btn btn-primary" :disabled="generating || !chosen.length || problems.length > 0" @click="confirming = true">
          {{ generating ? 'Compiling…' : 'Generate DOST Form 3-A' }}
        </button>
      </div>

      <div v-if="confirming" class="alert alert-warn confirm-panel" role="alertdialog" aria-label="Confirm Form 3-A">
        <span>Generate Form 3-A for {{ chosen.length }} {{ chosen.length === 1 ? 'expense' : 'expenses' }} (₱{{ formatPhp(totalDost + totalCitu) }})? {{ chosen.length === 1 ? 'It' : 'They' }} will be marked liquidated and can't be edited.</span>
        <span class="toolbar">
          <button type="button" class="btn btn-primary" :disabled="generating" @click="generate">Confirm</button>
          <button type="button" class="btn" @click="confirming = false">Cancel</button>
        </span>
      </div>
    </div>

    <div class="card">
      <h3>Generated reports</h3>
      <div v-if="!reports.length" class="empty">No reports yet for {{ project?.project_code }}.</div>
      <table v-else class="data-table">
        <thead><tr><th>Report no.</th><th>Period</th><th class="num">DOST (PHP)</th><th class="num">CIT-U (PHP)</th><th>Generated</th><th></th></tr></thead>
        <tbody>
          <tr v-for="r in reports" :key="r.id">
            <td><router-link :to="`/reports/${r.id}`">{{ r.report_number }}</router-link></td>
            <td class="nowrap">{{ formatDate(r.period_start) }} – {{ formatDate(r.period_end) }}</td>
            <td class="num">{{ formatPhp(r.total_disbursed_dost) }}</td>
            <td class="num">{{ formatPhp(r.total_citu_counterpart) }}</td>
            <td class="small">{{ formatDateTime(r.generated_at) }} · {{ r.generated_by }}</td>
            <td class="toolbar">
              <button v-if="canGenerate" type="button" class="btn btn-sm" @click="download(r, 'xlsx')">Excel</button>
              <button v-if="canGenerate" type="button" class="btn btn-sm" @click="download(r, 'pdf')">PDF</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.summary-bar { display: flex; gap: 1.2rem; align-items: center; justify-content: flex-end; flex-wrap: wrap; margin-top: 0.8rem; padding-top: 0.8rem; border-top: 1px solid var(--border); font-size: 0.9rem; }
.confirm-panel { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 0.6rem; margin-top: 0.8rem; }
.mt-md { margin-top: 0.7rem; }
.nowrap { white-space: nowrap; }
</style>
