<script setup>
// REQ-405 / REQ-406: KPI read-out from the activity log and SUS results (SDD Table 4.2).
import { ref, onMounted, watch } from 'vue'
import { apiJson } from '../services/api'
import { useAuthStore } from '../stores/auth'

const authStore = useAuthStore()
const projects = ref([])
const projectId = ref('')
const kpi = ref(null)
const sus = ref(null)
const caps = ref(null)
const sync = ref(null)
const error = ref('')

async function load() {
  error.value = ''
  try {
    const q = projectId.value ? `?project_id=${projectId.value}` : ''
    ;[kpi.value, sus.value, caps.value] = await Promise.all([
      apiJson(`/api/kpi/summary${q}`), apiJson('/api/sus/summary'), apiJson('/api/system/capabilities')
    ])
  } catch (e) {
    error.value = e.message
  }
}
onMounted(async () => {
  try { projects.value = await apiJson('/api/projects') } catch { /* optional */ }
  load()
})
watch(projectId, load)

async function retrySync() {
  try { sync.value = await apiJson('/api/receipts/sync', { method: 'POST' }) } catch (e) { error.value = e.message }
}

const fmt = (v, unit = '') => (v === null || v === undefined ? 'No data yet' : `${v}${unit}`)
const minutes = s => (s === null || s === undefined ? null : (s / 60).toFixed(1))
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>Evaluation</h2>
        <p class="subtitle">Measurements for the KPIs in SDD Table 4.2, read from the activity log. They describe real use of the system; compare them with the As-Is baseline from the timed simulation (SDD §4.6).</p>
      </div>
      <select v-model="projectId" class="select select-inline" aria-label="Project">
        <option value="">All projects</option>
        <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.project_code }}</option>
      </select>
    </div>
    <div v-if="error" class="alert alert-error">{{ error }}</div>

    <div v-if="kpi" class="card">
      <h3>Key performance indicators</h3>
      <table class="data-table">
        <thead><tr><th>KPI</th><th>Measured</th><th>Target</th><th>Basis</th></tr></thead>
        <tbody>
          <tr>
            <td>K1 Report preparation time</td>
            <td>{{ kpi.k1_report_minutes.count ? `mean ${kpi.k1_report_minutes.mean} min, median ${kpi.k1_report_minutes.median} min (${kpi.k1_within_target}/${kpi.k1_report_minutes.count} within target)` : 'No data yet' }}</td>
            <td>≤ 60 min per report</td>
            <td class="small muted">Opening the report generator → first export</td>
          </tr>
          <tr>
            <td>K2 Encoding time per receipt</td>
            <td>
              {{ kpi.k2_encoding_seconds.count ? `mean ${minutes(kpi.k2_encoding_seconds.mean)} min (n=${kpi.k2_encoding_seconds.count})` : 'No data yet' }}
              <div class="small muted" v-if="kpi.k2_encoding_seconds.count">OCR {{ kpi.k2_encoding_seconds_ocr.count ? minutes(kpi.k2_encoding_seconds_ocr.mean) + ' min' : '—' }} · manual {{ kpi.k2_encoding_seconds_manual.count ? minutes(kpi.k2_encoding_seconds_manual.mean) + ' min' : '—' }}</div>
            </td>
            <td>Lower than baseline</td>
            <td class="small muted">Start of encoding → confirmed record</td>
          </tr>
          <tr><td>K5 Evidence linkage rate</td><td>{{ fmt(kpi.k5_evidence_linkage_pct, '%') }}</td><td>100%</td><td class="small muted">Expenses with a receipt image</td></tr>
          <tr><td>K8 Funding-source coverage</td><td>{{ fmt(kpi.k8_funding_coverage_pct, '%') }}</td><td>100%</td><td class="small muted">Expenses tagged DOST or CIT-U</td></tr>
          <tr><td>K9 Classification agreement</td><td>{{ fmt(kpi.k9_classification_agreement_pct, '%') }} <span class="small muted">({{ kpi.k9_rule_matched_expenses }} rule-matched)</span></td><td>To be set by the team</td><td class="small muted">Rule suggestions kept without override</td></tr>
          <tr><td>K10 Corrections / returns</td><td>{{ kpi.k10_ocr_field_corrections }} OCR field corrections · {{ kpi.k10_expense_edits }} edits · {{ kpi.k10_expenses_returned }} returned</td><td>Lower than baseline</td><td class="small muted">Activity log</td></tr>
          <tr><td>K15 Usability (SUS)</td><td>{{ kpi.k15_sus_responses ? `${kpi.k15_sus_mean} (n=${kpi.k15_sus_responses})` : 'No responses yet' }}</td><td>≥ 70</td><td class="small muted"><router-link to="/survey">SUS questionnaire</router-link></td></tr>
        </tbody>
      </table>
      <p v-for="(n, i) in kpi.notes" :key="i" class="small muted" style="margin-top: 0.5rem">{{ n }}</p>
      <p class="small muted">OCR accuracy (K13) is measured offline with <code>scripts/ocr_benchmark.py</code> on a labelled set of at least 100 receipts.</p>
    </div>

    <div v-if="sus && sus.responses" class="card">
      <h3>SUS results</h3>
      <p>Mean {{ sus.mean }} · median {{ sus.median }} · range {{ sus.min }}–{{ sus.max }} · {{ sus.responses }} response(s) ·
        <span class="badge" :class="sus.meets_target ? 'badge-ok' : 'badge-warn'">{{ sus.meets_target ? 'Meets SUS ≥ 70' : 'Below SUS 70' }}</span>
      </p>
      <table class="data-table" style="margin-top: 0.5rem">
        <thead><tr><th>Item</th><th class="num">Mean answer (1–5)</th></tr></thead>
        <tbody><tr v-for="(m, i) in sus.item_means" :key="i"><td>Q{{ i + 1 }}</td><td class="num">{{ m }}</td></tr></tbody>
      </table>
    </div>

    <div v-if="caps" class="card">
      <h3>Services</h3>
      <dl class="kv">
        <dt>OCR engine</dt><dd>{{ caps.ocr_available ? caps.ocr_engine : 'None installed (manual entry)' }}</dd>
        <dt>Receipt storage</dt><dd>{{ caps.storage_mode === 'drive' ? 'Google Drive' : 'Local folder' }}{{ caps.storage_mode === 'drive' && !caps.drive_configured ? ' (credentials missing)' : '' }}</dd>
        <dt>Report summary</dt><dd>{{ caps.ai_narrative === 'gemini' ? 'Gemini API with template fallback' : 'Template (no AI key set)' }}</dd>
      </dl>
      <div v-if="authStore.hasRole('ADMIN') && caps.storage_mode === 'drive'" class="toolbar" style="margin-top: 0.6rem">
        <button type="button" class="btn btn-sm" @click="retrySync">Retry pending Drive uploads</button>
        <span v-if="sync" class="small">{{ sync.archived }} archived, {{ sync.still_pending }} still pending</span>
      </div>
    </div>
  </div>
</template>
