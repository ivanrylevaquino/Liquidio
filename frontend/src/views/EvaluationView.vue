<script setup>
// REQ-405 / REQ-406: KPI scorecard, before-vs-after timing sheet, charts and SUS.
import { ref, computed, onMounted, watch } from 'vue'
import { apiJson } from '../services/api'
import { useAuthStore } from '../stores/auth'
import HBarChart from '../components/charts/HBarChart.vue'
import SusScale from '../components/charts/SusScale.vue'
import '../components/charts/viz.css'

const authStore = useAuthStore()
const projects = ref([])
const projectId = ref('')
const kpi = ref(null)
const sus = ref(null)
const caps = ref(null)
const baselines = ref([])
const canEditBaselines = computed(() => authStore.hasRole('APPROVER', 'ADMIN'))
const baselineMeta = ref({})
const edit = ref({})
const saving = ref(false)
const saved = ref('')
const sync = ref(null)
const error = ref('')

const AS_IS = '#a3a3a3'
const TO_BE = 'var(--series-dost)'
const SUS_ITEMS = [
  'Would like to use it frequently', 'Not unnecessarily complex', 'Easy to use', 'No need for technical support',
  'Functions are well integrated', 'Consistent', 'Quick to learn', 'Not cumbersome', 'Felt confident',
  'Little to learn before starting'
]

const TARGETS = [
  { rq: 'RQ5', title: 'Usability: SUS score of 70 or higher', tool: 'the System Usability Scale survey (Survey page), answered by project office staff' },
  { rq: 'RQ4', title: 'Report preparation time compared with the old workflow', tool: 'the timing sheet below (before) and the activity log timer (with Liquidio)' },
  { rq: 'RQ2', title: 'OCR accuracy on Philippine receipts', tool: 'the OCR confirm step (fields kept or corrected by staff) shown in the charts below' }
]

async function loadKpis() {
  const q = projectId.value ? `?project_id=${projectId.value}` : ''
  kpi.value = await apiJson(`/api/kpi/summary${q}`)
}
async function loadAll() {
  error.value = ''
  try {
    const [, s, c, b] = await Promise.all([
      loadKpis(), apiJson('/api/sus/summary'), apiJson('/api/system/capabilities'), apiJson('/api/kpi/baselines')
    ])
    sus.value = s
    caps.value = c
    setBaselines(b)
  } catch (e) {
    error.value = e.message
  }
}
function setBaselines(b) {
  baselines.value = b.rows
  baselineMeta.value = { updated_at: b.updated_at, updated_by: b.updated_by }
  const e = {}
  for (const r of b.rows) e[r.key] = { as_is: r.as_is_minutes ?? '', to_be: r.to_be_minutes ?? '', note: r.note ?? '' }
  edit.value = e
}
onMounted(async () => {
  try { projects.value = await apiJson('/api/projects') } catch { /* optional */ }
  loadAll()
})
watch(projectId, () => loadKpis().catch(e => { error.value = e.message }))

// ---------- helpers
const num = v => (v === '' || v === null || v === undefined || Number.isNaN(Number(v)) ? null : Number(v))
const min1 = v => `${Number(v).toFixed(1)} min`
const pct0 = v => `${Number(v).toFixed(0)}%`
const savedBaseline = key => num(baselines.value.find(r => r.key === key)?.as_is_minutes)
const phases = computed(() => baselines.value.filter(r => r.kind === 'phase'))
const kpiRows = computed(() => baselines.value.filter(r => r.kind === 'kpi'))
function delta(asIs, toBe) {
  const a = num(asIs), b = num(toBe)
  if (a == null || b == null) return { d: null, pct: null }
  return { d: a - b, pct: a > 0 ? ((a - b) / a) * 100 : null }
}
const totals = computed(() => {
  const ps = phases.value.map(p => edit.value[p.key] || {})
  const a = ps.every(p => num(p.as_is) != null) ? ps.reduce((s, p) => s + num(p.as_is), 0) : null
  const b = ps.every(p => num(p.to_be) != null) ? ps.reduce((s, p) => s + num(p.to_be), 0) : null
  return { as_is: a, to_be: b, ...delta(a, b) }
})

async function saveBaselines() {
  saving.value = true
  saved.value = ''
  error.value = ''
  try {
    const rows = baselines.value.map(r => ({
      key: r.key,
      as_is_minutes: num(edit.value[r.key].as_is),
      to_be_minutes: r.kind === 'phase' ? num(edit.value[r.key].to_be) : null,
      note: edit.value[r.key].note || null
    }))
    setBaselines(await apiJson('/api/kpi/baselines', { method: 'PUT', body: JSON.stringify({ rows }) }))
    saved.value = 'Saved.'
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

// ---------- scorecard
const cards = computed(() => {
  const k = kpi.value
  if (!k) return []
  const out = []
  const k1Base = savedBaseline('k1')
  if (k.k1_report_minutes.count) {
    const m = k.k1_report_minutes.mean
    let s = `${k.k1_report_minutes.count} report(s) took ${min1(m)} on average (longest ${min1(k.k1_report_minutes.max)}).`
    if (k1Base) s += ` Before: ${min1(k1Base)} per report, ${pct0((1 - m / k1Base) * 100)} less time.`
    out.push({ code: 'K1', title: 'Report preparation time', value: min1(m), target: '≤ 60 min per report', status: m <= 60 ? 'met' : 'miss', text: s })
  } else {
    out.push({ code: 'K1', title: 'Report preparation time', value: '—', target: '≤ 60 min per report', status: 'nodata', text: 'Generate and export a report to measure this.' })
  }
  const k2 = k.k2_encoding_seconds
  const k2Base = savedBaseline('k2')
  if (k2.count) {
    const m = k2.mean / 60
    let s = `${k2.count} receipt(s) encoded in ${min1(m)} on average.`
    if (k.k2_encoding_seconds_ocr.count && k.k2_encoding_seconds_manual.count) {
      s += ` With OCR ${min1(k.k2_encoding_seconds_ocr.mean / 60)}, typed by hand ${min1(k.k2_encoding_seconds_manual.mean / 60)}.`
    }
    if (k2Base) s += ` Before: ${min1(k2Base)} per receipt.`
    out.push({ code: 'K2', title: 'Encoding time per receipt', value: min1(m), target: 'Lower than before',
      status: k2Base ? (m < k2Base ? 'met' : 'miss') : 'baseline', text: k2Base ? s : `${s} Enter the before time below to compare.` })
  } else {
    out.push({ code: 'K2', title: 'Encoding time per receipt', value: '—', target: 'Lower than before', status: 'nodata', text: 'Encode an expense to measure this.' })
  }
  const share = (code, title, v, text) => out.push({ code, title, value: v == null ? '—' : pct0(v), target: '100%',
    status: v == null ? 'nodata' : v >= 100 ? 'met' : 'miss', text })
  share('K5', 'Receipts linked to expenses', k.k5_evidence_linkage_pct,
    k.k5_evidence_linkage_pct == null ? 'No expenses yet.' : `${pct0(k.k5_evidence_linkage_pct)} of expenses (not counting rejected ones) have their receipt image attached.`)
  share('K8', 'Expenses tagged DOST or CIT-U', k.k8_funding_coverage_pct,
    k.k8_funding_coverage_pct == null ? 'No expenses yet.' : `${pct0(k.k8_funding_coverage_pct)} of expenses are charged to DOST or CIT-U.`)
  out.push({ code: 'K9', title: 'Funding suggestions kept', value: k.k9_classification_agreement_pct == null ? '—' : pct0(k.k9_classification_agreement_pct),
    target: 'Set by the team', status: k.k9_rule_matched_expenses ? 'info' : 'nodata',
    text: k.k9_rule_matched_expenses ? `${k.k9_rule_matched_expenses} expense(s) matched a rule; staff kept the suggestion in ${pct0(k.k9_classification_agreement_pct)} of them.` : 'No expense has matched a rule yet.' })
  const fixes = k.k10_ocr_field_corrections + k.k10_expense_edits + k.k10_expenses_returned
  out.push({ code: 'K10', title: 'Corrections and returns', value: String(fixes), target: 'Lower than before', status: 'info',
    text: `${k.k10_ocr_field_corrections} OCR field correction(s), ${k.k10_expense_edits} edit(s), ${k.k10_expenses_returned} return(s) by the approver.` })
  const kept = k.ocr_fields.filter(f => f.kept_pct != null)
  out.push({ code: 'K13', title: 'OCR field accuracy', value: kept.length ? pct0(kept.reduce((s, f) => s + f.kept_pct, 0) / kept.length) : '—',
    target: 'Benchmark ≥ 100 receipts', status: 'info',
    text: kept.length ? `In use, staff kept the OCR value ${pct0(kept.reduce((s, f) => s + f.kept_pct, 0) / kept.length)} of the time across ${k.ocr_receipts_confirmed} receipt(s). The formal figure comes from scripts/ocr_benchmark.py.` : 'Measured offline with scripts/ocr_benchmark.py on a labelled set.' })
  out.push({ code: 'K15', title: 'Usability (SUS)', value: k.k15_sus_mean == null ? '—' : String(k.k15_sus_mean), target: '≥ 70',
    status: k.k15_sus_mean == null ? 'nodata' : k.k15_sus_mean >= 70 ? 'met' : 'miss',
    text: k.k15_sus_mean == null ? 'Ask staff to fill in the Survey page.' : `Rated "${sus.value?.band}" by ${k.k15_sus_responses} respondent(s).` })
  return out
})
const STATUS = {
  met: { cls: 'badge-ok', text: 'Meets target' },
  miss: { cls: 'badge-flag', text: 'Not yet' },
  info: { cls: 'badge-info', text: 'For discussion' },
  baseline: { cls: 'badge-warn', text: 'Needs before time' },
  nodata: { cls: 'badge-muted', text: 'No data yet' }
}

// ---------- charts
const phaseChart = computed(() => {
  const rows = phases.value.map(p => ({ key: p.key, label: p.label, values: { as_is: num(edit.value[p.key]?.as_is), to_be: num(edit.value[p.key]?.to_be) } }))
  if (totals.value.as_is != null || totals.value.to_be != null) rows.push({ key: 'total', label: 'Total per report', values: { as_is: totals.value.as_is, to_be: totals.value.to_be } })
  return rows.filter(r => r.values.as_is != null || r.values.to_be != null)
})
const k1Rows = computed(() => {
  const rows = (kpi.value?.k1_reports || []).map(r => ({ key: `r${r.report_id}`, label: r.report_number, values: { value: r.minutes } }))
  const base = savedBaseline('k1')
  if (base) rows.unshift({ key: 'before', label: 'Before (old workflow)', values: { value: base }, color: AS_IS })
  return rows
})
const k2Rows = computed(() => {
  const k = kpi.value
  if (!k) return []
  const rows = []
  const base = savedBaseline('k2')
  if (base) rows.push({ key: 'before', label: 'Before (old workflow)', values: { value: base }, color: AS_IS })
  if (k.k2_encoding_seconds_ocr.count) rows.push({ key: 'ocr', label: 'With OCR', note: `${k.k2_encoding_seconds_ocr.count} receipt(s)`, values: { value: k.k2_encoding_seconds_ocr.mean / 60 } })
  if (k.k2_encoding_seconds_manual.count) rows.push({ key: 'manual', label: 'Typed by hand', note: `${k.k2_encoding_seconds_manual.count} receipt(s)`, values: { value: k.k2_encoding_seconds_manual.mean / 60 } })
  return rows
})
const ocrRows = computed(() => (kpi.value?.ocr_fields || []).filter(f => f.kept_pct != null)
  .sort((a, b) => a.kept_pct - b.kept_pct)
  .map(f => ({ key: f.field, label: f.label, note: `${f.corrected} corrected · ${f.missed} not found · of ${f.receipts}`, values: { value: f.kept_pct } })))
const susRows = computed(() => (sus.value?.item_contributions || []).map((v, i) => ({ key: `q${i + 1}`, label: `Q${i + 1} ${SUS_ITEMS[i]}`, values: { value: v } })).filter(r => r.values.value != null))

async function retrySync() {
  try { sync.value = await apiJson('/api/receipts/sync', { method: 'POST' }) } catch (e) { error.value = e.message }
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h2>Evaluation</h2>
        <p class="subtitle">Progress against the three evaluation targets. Times come from the activity log; the "before" times come from the team's timed simulation.</p>
      </div>
      <select v-model="projectId" class="select select-inline" aria-label="Project">
        <option value="">All projects</option>
        <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.project_code }}</option>
      </select>
    </div>
    <div v-if="error" class="alert alert-error">{{ error }}</div>

    <div class="alert alert-warn" role="note">Any numbers on this page before the evaluation with project office staff are test data from the team, not results.</div>

    <section class="card" aria-label="Evaluation targets">
      <h3>Evaluation targets</h3>
      <ul class="targets">
        <li v-for="t in TARGETS" :key="t.rq">
          <div class="target-top"><strong>{{ t.title }}</strong> <span class="badge badge-muted">{{ t.rq }}</span></div>
          <div class="small">Not yet measured with project office staff</div>
          <div class="small muted">Collected with: {{ t.tool }}</div>
        </li>
      </ul>
    </section>

    <!-- Scorecard -->
    <div v-if="kpi" class="score-grid">
      <div v-for="c in cards" :key="c.code" class="card score">
        <div class="score-top">
          <span class="code">{{ c.code }}</span>
          <span class="badge" :class="STATUS[c.status].cls">{{ STATUS[c.status].text }}</span>
        </div>
        <div class="score-title">{{ c.title }}</div>
        <div class="score-value">{{ c.value }}</div>
        <div class="small muted">Target: {{ c.target }}</div>
        <p class="score-text">{{ c.text }}</p>
      </div>
    </div>

    <!-- Before vs after -->
    <div class="card">
      <h3>Before vs. after (timed simulation)</h3>
      <p class="small muted">Minutes per report for the same set of receipts, timed in the old workflow (As-Is) and in Liquidio (To-Be). Δ% = (As-Is − To-Be) ÷ As-Is.</p>
      <div class="table-wrap">
        <table class="data-table timing">
          <thead><tr><th>Phase</th><th class="num">As-Is (min)</th><th class="num">To-Be (min)</th><th class="num">Δ (min)</th><th class="num">Δ%</th></tr></thead>
          <tbody>
            <tr v-for="p in phases" :key="p.key">
              <td>{{ p.label }}</td>
              <td class="num"><input v-model="edit[p.key].as_is" class="input mini" type="number" :readonly="!canEditBaselines" min="0" step="0.5" :aria-label="`${p.label} As-Is minutes`" /></td>
              <td class="num"><input v-model="edit[p.key].to_be" class="input mini" type="number" :readonly="!canEditBaselines" min="0" step="0.5" :aria-label="`${p.label} To-Be minutes`" /></td>
              <td class="num">{{ delta(edit[p.key].as_is, edit[p.key].to_be).d == null ? '—' : delta(edit[p.key].as_is, edit[p.key].to_be).d.toFixed(1) }}</td>
              <td class="num">{{ delta(edit[p.key].as_is, edit[p.key].to_be).pct == null ? '—' : pct0(delta(edit[p.key].as_is, edit[p.key].to_be).pct) }}</td>
            </tr>
            <tr class="total">
              <td><strong>Total per report (K1)</strong></td>
              <td class="num">{{ totals.as_is == null ? '—' : totals.as_is.toFixed(1) }}</td>
              <td class="num">{{ totals.to_be == null ? '—' : totals.to_be.toFixed(1) }}</td>
              <td class="num">{{ totals.d == null ? '—' : totals.d.toFixed(1) }}</td>
              <td class="num">{{ totals.pct == null ? '—' : pct0(totals.pct) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="kpi-base">
        <div v-for="r in kpiRows" :key="r.key" class="form-group">
          <label :for="`base-${r.key}`">{{ r.label }}, before Liquidio</label>
          <input :id="`base-${r.key}`" v-model="edit[r.key].as_is" class="input" type="number" min="0" step="0.5" placeholder="minutes" :readonly="!canEditBaselines" />
        </div>
      </div>
      <div class="toolbar mt-sm">
        <button v-if="canEditBaselines" type="button" class="btn btn-primary" :disabled="saving" @click="saveBaselines">{{ saving ? 'Saving…' : 'Save times' }}</button>
        <span class="small muted">{{ saved }} <template v-if="baselineMeta.updated_by">Last saved by {{ baselineMeta.updated_by }}.</template></span>
      </div>
      <div v-if="phaseChart.length" class="mt-lg">
        <HBarChart :rows="phaseChart" :series="[{ key: 'as_is', label: 'Before (As-Is)', color: AS_IS }, { key: 'to_be', label: 'With Liquidio (To-Be)', color: TO_BE }]"
          :format="v => `${Number(v).toFixed(0)} min`" :label-width="230" caption="Minutes per phase, before and after" />
      </div>
    </div>

    <div v-if="kpi" class="chart-grid">
      <div class="card">
        <h3>Report preparation time (K1)</h3>
        <HBarChart :rows="k1Rows" :format="v => `${Number(v).toFixed(0)} min`" :reference="{ value: 60, label: 'Target 60 min' }"
          caption="From opening the report generator to the first export" />
      </div>
      <div class="card">
        <h3>Encoding time per receipt (K2)</h3>
        <HBarChart :rows="k2Rows" :format="v => `${Number(v).toFixed(1)} min`" caption="Average minutes from starting to confirming a receipt" />
      </div>
      <div class="card">
        <h3>OCR fields kept as read</h3>
        <HBarChart :rows="ocrRows" :max="100" :format="v => `${Number(v).toFixed(0)}%`" :label-width="150"
          caption="Share of confirmed receipts where staff kept the OCR value; lowest first" />
      </div>
      <div class="card">
        <h3>Usability (SUS, K15)</h3>
        <SusScale :mean="sus?.mean ?? null" :scores="sus?.scores || []" :band="sus?.band" />
        <div v-if="susRows.length" class="mt-lg">
          <HBarChart :rows="susRows" :max="4" :format="v => Number(v).toFixed(1)" :label-width="250"
            caption="Points each statement adds (0–4); negative statements are flipped, so longer is better" />
        </div>
        <p v-else class="small muted">No responses yet: ask staff to fill in the <router-link to="/survey">Survey</router-link>.</p>
      </div>
    </div>

    <p v-for="(n, i) in kpi?.notes || []" :key="i" class="small muted">{{ n }}</p>

    <div v-if="caps" class="card">
      <h3>Services</h3>
      <dl class="kv">
        <dt>OCR engine</dt><dd>{{ caps.ocr_available ? caps.ocr_engine : 'None installed (manual entry)' }}</dd>
        <dt>Receipt storage</dt><dd>{{ caps.storage_mode === 'drive' ? 'Google Drive' : 'Local folder' }}{{ caps.storage_mode === 'drive' && !caps.drive_configured ? ' (credentials missing)' : '' }}</dd>
        <dt>Report summary</dt><dd>{{ caps.ai_narrative === 'gemini' ? 'Gemini API with template fallback' : 'Template (no AI key set)' }}</dd>
      </dl>
      <div v-if="authStore.hasRole('ADMIN') && caps.storage_mode === 'drive'" class="toolbar mt-sm">
        <button type="button" class="btn btn-sm" @click="retrySync">Retry pending Drive uploads</button>
        <span v-if="sync" class="small">{{ sync.archived }} archived, {{ sync.still_pending }} still pending</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.targets { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 0.75rem; }
.targets li { border-left: 3px solid var(--gold); padding-left: 0.75rem; display: flex; flex-direction: column; gap: 2px; }
.target-top { display: flex; justify-content: space-between; gap: 0.5rem; }
.score-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 0.75rem; }
.score { display: flex; flex-direction: column; gap: 0.2rem; }
.score-top { display: flex; justify-content: space-between; align-items: center; }
.code { font-size: 0.75rem; font-weight: 700; color: var(--text-muted); }
.score-title { font-weight: 600; color: #1e293b; }
.score-value { font-size: 1.7rem; font-weight: 650; color: #191919; line-height: 1.2; }
.score-text { font-size: 0.82rem; color: #334155; margin-top: 0.3rem; line-height: 1.4; }
.chart-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 1rem; }
.timing .mini { width: 100px; text-align: right; }
.timing tr.total td { border-top: 2px solid var(--border); }
.kpi-base { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 0.75rem; margin-top: 0.8rem; }
@media (max-width: 520px) { .chart-grid { grid-template-columns: 1fr; } }
.mt-sm { margin-top: 0.6rem; }
.mt-lg { margin-top: 1rem; }
</style>
